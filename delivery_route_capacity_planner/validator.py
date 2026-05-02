from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from enum import Enum

from models import PlanningInput, PlanningResult, VehicleRoute, RiskType
from assignment import VehicleAssigner
from routing import RouteOptimizer, TimeWindowValidator
from risk_detector import RiskAggregator


class ValidationStatus(Enum):
    PASS = "通过"
    WARN = "警告"
    FAIL = "失败"


@dataclass
class ValidationResult:
    test_name: str
    status: ValidationStatus
    message: str
    details: Dict[str, Any]
    suggestion: str = ""


class RoutePlanner:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
    
    def plan(self) -> PlanningResult:
        result = PlanningResult()
        
        assigner = VehicleAssigner(self.input)
        result = assigner.assign()
        
        optimizer = RouteOptimizer(self.input)
        result = optimizer.optimize_all_routes(result)
        
        tw_validator = TimeWindowValidator(self.input)
        result = tw_validator.validate_all_routes(result)
        
        risk_aggregator = RiskAggregator(self.input)
        result = risk_aggregator.detect_all_risks(result)
        
        result.risks = RiskAggregator.sort_risks_by_severity(result.risks)
        
        return result


class PlanningValidator:
    @staticmethod
    def validate_basic_assignment(result: PlanningResult) -> ValidationResult:
        details = {}
        
        if result.unassigned_orders:
            return ValidationResult(
                test_name="基础分配检查",
                status=ValidationStatus.FAIL,
                message=f"存在未分配订单: {len(result.unassigned_orders)} 个",
                details={
                    "unassigned_count": len(result.unassigned_orders),
                    "unassigned_orders": [o.id for o in result.unassigned_orders]
                },
                suggestion="检查车辆数量和容量是否满足需求"
            )
        
        if result.unassigned_delivery_points:
            return ValidationResult(
                test_name="基础分配检查",
                status=ValidationStatus.FAIL,
                message=f"存在未分配配送点: {len(result.unassigned_delivery_points)} 个",
                details={
                    "unassigned_count": len(result.unassigned_delivery_points),
                    "unassigned_points": [dp.id for dp in result.unassigned_delivery_points]
                }
            )
        
        details["routes_count"] = len(result.routes)
        details["vehicles_used"] = result.total_vehicles_used
        details["total_distance"] = result.total_distance_km
        
        return ValidationResult(
            test_name="基础分配检查",
            status=ValidationStatus.PASS,
            message="所有配送点和订单已成功分配",
            details=details
        )
    
    @staticmethod
    def validate_overload(route: VehicleRoute) -> ValidationResult:
        details = {
            "vehicle": route.vehicle.name,
            "max_weight": route.vehicle.max_weight,
            "total_weight": route.total_weight,
            "weight_utilization": route.weight_utilization
        }
        
        if route.vehicle.max_volume:
            details["max_volume"] = route.vehicle.max_volume
            details["total_volume"] = route.total_volume
            details["volume_utilization"] = route.volume_utilization
        
        if route.weight_utilization > 1.0:
            overload_percent = (route.weight_utilization - 1) * 100
            return ValidationResult(
                test_name=f"超载检查 - {route.vehicle.name}",
                status=ValidationStatus.FAIL,
                message=f"车辆载重超载 {overload_percent:.1f}%",
                details=details,
                suggestion=f"建议重新分配订单，当前载重 {route.total_weight:.1f}kg 超过最大载重 {route.vehicle.max_weight:.1f}kg"
            )
        
        if route.vehicle.max_volume and route.volume_utilization:
            if route.volume_utilization > 1.0:
                overload_percent = (route.volume_utilization - 1) * 100
                return ValidationResult(
                    test_name=f"超载检查 - {route.vehicle.name}",
                    status=ValidationStatus.FAIL,
                    message=f"车辆体积超载 {overload_percent:.1f}%",
                    details=details,
                    suggestion=f"建议重新分配订单，当前体积 {route.total_volume:.2f}m³ 超过最大体积 {route.vehicle.max_volume:.2f}m³"
                )
        
        if route.weight_utilization < 0.3 and len(route.stops) > 0:
            return ValidationResult(
                test_name=f"超载检查 - {route.vehicle.name}",
                status=ValidationStatus.WARN,
                message=f"车辆载重利用率较低 ({route.weight_utilization*100:.1f}%)",
                details=details,
                suggestion="考虑合并路线以提高车辆利用率"
            )
        
        return ValidationResult(
            test_name=f"超载检查 - {route.vehicle.name}",
            status=ValidationStatus.PASS,
            message="车辆容量使用正常",
            details=details
        )
    
    @staticmethod
    def validate_time_windows(result: PlanningResult) -> List[ValidationResult]:
        validation_results = []
        
        for route in result.routes:
            for i, stop in enumerate(route.stops):
                if RiskType.TIME_WINDOW_VIOLATION in stop.risks:
                    time_window = None
                    for order in stop.orders:
                        if order.time_window:
                            time_window = order.time_window
                            break
                    if not time_window and stop.delivery_point.default_time_window:
                        time_window = stop.delivery_point.default_time_window
                    
                    validation_results.append(ValidationResult(
                        test_name=f"时间窗检查 - {stop.delivery_point.name}",
                        status=ValidationStatus.FAIL,
                        message=f"第 {i+1} 站配送时间窗无法满足",
                        details={
                            "vehicle": route.vehicle.name,
                            "delivery_point": stop.delivery_point.name,
                            "arrival_time": stop.arrival_time.strftime("%H:%M") if stop.arrival_time else None,
                            "time_window": str(time_window) if time_window else None,
                            "stop_index": i + 1
                        },
                        suggestion="考虑调整配送顺序或更换更早出发的车辆"
                    ))
                else:
                    validation_results.append(ValidationResult(
                        test_name=f"时间窗检查 - {stop.delivery_point.name}",
                        status=ValidationStatus.PASS,
                        message="时间窗约束满足",
                        details={
                            "vehicle": route.vehicle.name,
                            "delivery_point": stop.delivery_point.name,
                            "arrival_time": stop.arrival_time.strftime("%H:%M") if stop.arrival_time else None
                        }
                    ))
        
        return validation_results
    
    @staticmethod
    def validate_routes(result: PlanningResult) -> Dict[str, List[ValidationResult]]:
        all_results: Dict[str, List[ValidationResult]] = {
            "basic": [],
            "overload": [],
            "time_window": [],
            "risks": []
        }
        
        all_results["basic"].append(PlanningValidator.validate_basic_assignment(result))
        
        for route in result.routes:
            all_results["overload"].append(PlanningValidator.validate_overload(route))
        
        all_results["time_window"].extend(PlanningValidator.validate_time_windows(result))
        
        for risk in result.risks:
            severity = risk.get("severity", "low")
            status = ValidationStatus.FAIL if severity == "high" else (
                ValidationStatus.WARN if severity == "medium" else ValidationStatus.WARN
            )
            
            all_results["risks"].append(ValidationResult(
                test_name=f"风险检测 - {risk.get('type', '未知')}",
                status=status,
                message=risk.get("details", ""),
                details=risk,
                suggestion=risk.get("suggestion", "")
            ))
        
        return all_results
    
    @staticmethod
    def generate_summary(validation_results: Dict[str, List[ValidationResult]]) -> Dict[str, Any]:
        all_tests: List[ValidationResult] = []
        for category, tests in validation_results.items():
            all_tests.extend(tests)
        
        passed = sum(1 for t in all_tests if t.status == ValidationStatus.PASS)
        warned = sum(1 for t in all_tests if t.status == ValidationStatus.WARN)
        failed = sum(1 for t in all_tests if t.status == ValidationStatus.FAIL)
        
        overall_status = ValidationStatus.PASS
        if failed > 0:
            overall_status = ValidationStatus.FAIL
        elif warned > 0:
            overall_status = ValidationStatus.WARN
        
        return {
            "overall_status": overall_status,
            "total_tests": len(all_tests),
            "passed": passed,
            "warned": warned,
            "failed": failed,
            "failed_tests": [t for t in all_tests if t.status == ValidationStatus.FAIL],
            "warned_tests": [t for t in all_tests if t.status == ValidationStatus.WARN]
        }


class TestSuite:
    @staticmethod
    def run_test(test_name: str, input_data: PlanningInput) -> Dict[str, Any]:
        print(f"\n{'='*60}")
        print(f"测试: {test_name}")
        print(f"{'='*60}")
        
        planner = RoutePlanner(input_data)
        result = planner.plan()
        
        print(f"\n--- 规划结果 ---")
        print(f"使用车辆数: {result.total_vehicles_used}")
        print(f"总里程: {result.total_distance_km:.2f} km")
        
        for i, route in enumerate(result.routes):
            print(f"\n  路线 {i+1}: {route.vehicle.name}")
            print(f"    配送点数: {len(route.stops)}")
            print(f"    总载重: {route.total_weight:.1f} kg (利用率: {route.weight_utilization*100:.1f}%)")
            print(f"    总里程: {route.total_distance_km:.2f} km")
            if route.departure_time:
                print(f"    出发时间: {route.departure_time.strftime('%H:%M')}")
            if route.return_time:
                print(f"    返回时间: {route.return_time.strftime('%H:%M')}")
            
            print(f"    配送顺序:")
            for j, stop in enumerate(route.stops):
                arrival_info = ""
                if stop.arrival_time:
                    arrival_info = f" (到达: {stop.arrival_time.strftime('%H:%M')})"
                print(f"      {j+1}. {stop.delivery_point.name}{arrival_info}")
        
        validation = PlanningValidator.validate_routes(result)
        summary = PlanningValidator.generate_summary(validation)
        
        print(f"\n--- 验证结果 ---")
        print(f"总体状态: {summary['overall_status'].value}")
        print(f"通过: {summary['passed']}, 警告: {summary['warned']}, 失败: {summary['failed']}")
        
        if summary["failed_tests"]:
            print(f"\n❌ 失败项:")
            for test in summary["failed_tests"]:
                print(f"  - {test.test_name}: {test.message}")
                if test.suggestion:
                    print(f"    建议: {test.suggestion}")
        
        if summary["warned_tests"]:
            print(f"\n⚠️  警告项:")
            for test in summary["warned_tests"]:
                print(f"  - {test.test_name}: {test.message}")
                if test.suggestion:
                    print(f"    建议: {test.suggestion}")
        
        if result.has_risks:
            print(f"\n--- 风险提示 ---")
            for risk in result.risks:
                severity_marker = "🔴" if risk.get("severity") == "high" else (
                    "🟡" if risk.get("severity") == "medium" else "🟢"
                )
                print(f"  {severity_marker} [{risk.get('type')}] {risk.get('details', '')}")
                if risk.get("suggestion"):
                    print(f"     建议: {risk.get('suggestion')}")
        
        return {
            "test_name": test_name,
            "result": result,
            "validation": validation,
            "summary": summary
        }
    
    @staticmethod
    def run_all_tests() -> List[Dict[str, Any]]:
        import sample_data
        
        results = []
        
        print("\n" + "="*60)
        print("配送路线规划工具 - 完整测试套件")
        print("="*60)
        
        results.append(TestSuite.run_test(
            "✅ 正常场景（无高风险）",
            sample_data.create_normal_scenario_input()
        ))
        
        results.append(TestSuite.run_test(
            "❌ 超载测试场景",
            sample_data.create_overload_test_input()
        ))
        
        results.append(TestSuite.run_test(
            "❌ 时间窗违规测试场景",
            sample_data.create_time_window_violation_input()
        ))
        
        results.append(TestSuite.run_test(
            "⚠️  绕路检测测试场景",
            sample_data.create_detour_test_input()
        ))
        
        results.append(TestSuite.run_test(
            "📚 旧问题场景（对比测试）",
            sample_data.create_old_problematic_sample_input()
        ))
        
        print("\n" + "="*60)
        print("测试汇总")
        print("="*60)
        
        for r in results:
            summary = r["summary"]
            status_icon = "✅" if summary["overall_status"].value == "通过" else (
                "⚠️" if summary["overall_status"].value == "警告" else "❌"
            )
            print(f"{status_icon} {r['test_name']}: {summary['overall_status'].value}")
            print(f"   通过: {summary['passed']}, 警告: {summary['warned']}, 失败: {summary['failed']}")
        
        return results


if __name__ == "__main__":
    TestSuite.run_all_tests()
