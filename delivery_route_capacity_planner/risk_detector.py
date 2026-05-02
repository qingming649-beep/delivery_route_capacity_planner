from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from datetime import time

from models import (
    Warehouse, DeliveryPoint, Vehicle, Order,
    PlanningInput, PlanningResult, VehicleRoute, RouteStop,
    TimeWindow, RiskType
)
from distance import DistanceCalculator, TimeUtils, RouteMetrics


@dataclass
class RiskAssessment:
    risk_type: RiskType
    severity: str
    vehicle: Optional[str] = None
    delivery_point: Optional[str] = None
    details: str = ""
    suggestion: str = ""
    current_value: Optional[float] = None
    threshold_value: Optional[float] = None


class DetourDetector:
    DETOUR_THRESHOLD_RATIO = 1.3
    
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
        self.warehouse = input_data.warehouse
        
        all_locations = [self.warehouse] + input_data.delivery_points
        self.distance_matrix = DistanceCalculator.calculate_distance_matrix(all_locations)
    
    def calculate_direct_distance(self, route: VehicleRoute) -> float:
        if not route.stops:
            return 0.0
        
        delivery_points = [stop.delivery_point for stop in route.stops]
        
        all_locations = [self.warehouse] + delivery_points
        min_total = float('inf')
        
        for start_point in delivery_points:
            remaining = [p for p in delivery_points if p.id != start_point.id]
            ordered = RouteMetrics.nearest_neighbor_heuristic(
                start_point, remaining, self.distance_matrix
            )
            ordered = [start_point] + ordered
            
            distance = self.distance_matrix[(self.warehouse.id, ordered[0].id)]
            for i in range(len(ordered) - 1):
                distance += self.distance_matrix[(ordered[i].id, ordered[i + 1].id)]
            distance += self.distance_matrix[(ordered[-1].id, self.warehouse.id)]
            
            min_total = min(min_total, distance)
        
        return min_total if min_total != float('inf') else route.total_distance_km
    
    def detect_detour(self, route: VehicleRoute) -> List[RiskAssessment]:
        risks = []
        
        if len(route.stops) < 2:
            return risks
        
        actual_distance = route.total_distance_km
        estimated_optimal = self.calculate_direct_distance(route)
        
        if estimated_optimal <= 0:
            return risks
        
        detour_ratio = actual_distance / estimated_optimal
        
        if detour_ratio > self.DETOUR_THRESHOLD_RATIO:
            extra_km = actual_distance - estimated_optimal
            extra_percent = (detour_ratio - 1) * 100
            
            risks.append(RiskAssessment(
                risk_type=RiskType.DETOUR,
                severity="medium" if extra_percent > 50 else "low",
                vehicle=route.vehicle.name,
                details=f"路线可能绕路，建议检查配送顺序",
                suggestion=f"考虑使用最近邻算法或其他优化算法重新排序配送点，预计可减少 {extra_km:.1f} km",
                current_value=actual_distance,
                threshold_value=estimated_optimal * self.DETOUR_THRESHOLD_RATIO
            ))
        
        return risks
    
    def check_all_routes(self, result: PlanningResult) -> List[RiskAssessment]:
        all_risks = []
        for route in result.routes:
            all_risks.extend(self.detect_detour(route))
        return all_risks


class OverloadDetector:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
    
    def check_route(self, route: VehicleRoute) -> List[RiskAssessment]:
        risks = []
        
        weight_utilization = route.weight_utilization
        if weight_utilization > 1.0:
            overload_percent = (weight_utilization - 1) * 100
            overload_weight = route.total_weight - route.vehicle.max_weight
            
            risks.append(RiskAssessment(
                risk_type=RiskType.OVERLOAD,
                severity="high" if overload_percent > 20 else "medium",
                vehicle=route.vehicle.name,
                details=f"车辆载重超出 {overload_weight:.1f} kg ({overload_percent:.1f}%)",
                suggestion=f"建议分配部分订单到其他车辆，或更换更大载重的车辆。当前载重: {route.total_weight:.1f} kg, 最大载重: {route.vehicle.max_weight:.1f} kg",
                current_value=route.total_weight,
                threshold_value=route.vehicle.max_weight
            ))
        elif weight_utilization < 0.3 and len(route.stops) > 0:
            risks.append(RiskAssessment(
                risk_type=RiskType.OVERLOAD,
                severity="low",
                vehicle=route.vehicle.name,
                details=f"车辆载重利用率较低 ({weight_utilization*100:.1f}%)",
                suggestion=f"考虑合并路线以提高车辆利用率，减少车辆使用数量",
                current_value=route.total_weight,
                threshold_value=route.vehicle.max_weight * 0.3
            ))
        
        if route.vehicle.max_volume is not None and route.total_volume is not None:
            volume_utilization = route.volume_utilization or 0.0
            if volume_utilization > 1.0:
                overload_percent = (volume_utilization - 1) * 100
                overload_volume = route.total_volume - route.vehicle.max_volume
                
                risks.append(RiskAssessment(
                    risk_type=RiskType.OVERLOAD,
                    severity="high" if overload_percent > 20 else "medium",
                    vehicle=route.vehicle.name,
                    details=f"车辆体积超出 {overload_volume:.2f} m³ ({overload_percent:.1f}%)",
                    suggestion=f"体积超载可能导致无法装载，建议重新分配订单。当前体积: {route.total_volume:.2f} m³, 最大体积: {route.vehicle.max_volume:.2f} m³",
                    current_value=route.total_volume,
                    threshold_value=route.vehicle.max_volume
                ))
        
        return risks
    
    def check_all_routes(self, result: PlanningResult) -> List[RiskAssessment]:
        all_risks = []
        for route in result.routes:
            all_risks.extend(self.check_route(route))
        return all_risks


class UnassignedDetector:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
    
    def check(self, result: PlanningResult) -> List[RiskAssessment]:
        risks = []
        
        if result.unassigned_orders:
            total_unassigned_weight = sum(
                order.weight for order in result.unassigned_orders
            )
            
            risks.append(RiskAssessment(
                risk_type=RiskType.ORDER_NOT_ASSIGNED,
                severity="high",
                details=f"有 {len(result.unassigned_orders)} 个订单未分配，总重量: {total_unassigned_weight:.1f} kg",
                suggestion=f"检查车辆数量是否足够，或者是否有特殊需求的订单无法匹配车辆能力。未分配订单: {[o.id for o in result.unassigned_orders]}"
            ))
        
        if result.unassigned_delivery_points:
            risks.append(RiskAssessment(
                risk_type=RiskType.ORDER_NOT_ASSIGNED,
                severity="high",
                details=f"有 {len(result.unassigned_delivery_points)} 个配送点未分配",
                suggestion=f"配送点: {[dp.name for dp in result.unassigned_delivery_points]}"
            ))
        
        return risks


class RiskAggregator:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
        self.detour_detector = DetourDetector(input_data)
        self.overload_detector = OverloadDetector(input_data)
        self.unassigned_detector = UnassignedDetector(input_data)
    
    def detect_all_risks(self, result: PlanningResult) -> PlanningResult:
        all_risks: List[RiskAssessment] = []
        
        all_risks.extend(self.overload_detector.check_all_routes(result))
        all_risks.extend(self.detour_detector.check_all_routes(result))
        all_risks.extend(self.unassigned_detector.check(result))
        
        for risk in all_risks:
            risk_dict = {
                "type": risk.risk_type.value,
                "severity": risk.severity,
                "details": risk.details,
                "suggestion": risk.suggestion
            }
            if risk.vehicle:
                risk_dict["vehicle"] = risk.vehicle
            if risk.delivery_point:
                risk_dict["delivery_point"] = risk.delivery_point
            if risk.current_value is not None:
                risk_dict["current_value"] = risk.current_value
            if risk.threshold_value is not None:
                risk_dict["threshold_value"] = risk.threshold_value
            
            result.risks.append(risk_dict)
        
        return result
    
    @staticmethod
    def get_severity_priority(severity: str) -> int:
        priority_map = {
            "high": 3,
            "medium": 2,
            "low": 1
        }
        return priority_map.get(severity, 0)
    
    @staticmethod
    def sort_risks_by_severity(risks: List[dict]) -> List[dict]:
        return sorted(
            risks,
            key=lambda r: RiskAggregator.get_severity_priority(r.get("severity", "low")),
            reverse=True
        )
