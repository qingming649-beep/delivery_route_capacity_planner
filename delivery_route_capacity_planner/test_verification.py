#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
详细逐项验证测试文件
每项测试打印预期值和实际值，便于调试和验证
"""

import sys
from typing import Dict, Any, List, Tuple

from models import RiskType
from sample_data import (
    create_normal_scenario_input,
    create_overload_test_input,
    create_time_window_violation_input,
    create_detour_test_input
)
from validator import RoutePlanner, PlanningValidator
from distance import DistanceCalculator, TimeUtils, RouteMetrics
from risk_detector import DetourDetector, OverloadDetector, RiskAggregator


class TestResult:
    def __init__(self, name: str):
        self.name = name
        self.passed = True
        self.messages = []
    
    def assert_equal(self, actual: Any, expected: Any, description: str = ""):
        if actual == expected:
            self.messages.append(f"  ✓ {description}")
        else:
            self.passed = False
            self.messages.append(f"  ✗ {description}")
            self.messages.append(f"      预期值: {expected}")
            self.messages.append(f"      实际值: {actual}")
    
    def assert_true(self, condition: bool, description: str = ""):
        if condition:
            self.messages.append(f"  ✓ {description}")
        else:
            self.passed = False
            self.messages.append(f"  ✗ {description}")
            self.messages.append(f"      预期: True")
            self.messages.append(f"      实际: False")
    
    def assert_greater(self, actual: Any, threshold: Any, description: str = ""):
        if actual > threshold:
            self.messages.append(f"  ✓ {description}")
        else:
            self.passed = False
            self.messages.append(f"  ✗ {description}")
            self.messages.append(f"      预期: > {threshold}")
            self.messages.append(f"      实际: {actual}")
    
    def assert_less_or_equal(self, actual: Any, threshold: Any, description: str = ""):
        if actual <= threshold:
            self.messages.append(f"  ✓ {description}")
        else:
            self.passed = False
            self.messages.append(f"  ✗ {description}")
            self.messages.append(f"      预期: <= {threshold}")
            self.messages.append(f"      实际: {actual}")
    
    def add_info(self, message: str):
        self.messages.append(f"  ℹ {message}")
    
    def print_result(self):
        status = "✅ 通过" if self.passed else "❌ 失败"
        print(f"\n[{status}] {self.name}")
        for msg in self.messages:
            print(msg)


def print_header(title: str):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


# ========================================
# 测试1: 正常场景验证
# ========================================

def test_normal_scenario():
    print_header("测试1: 正常场景验证")
    
    input_data = create_normal_scenario_input()
    
    # --- 数据输入验证 ---
    tr = TestResult("1.1 输入数据验证")
    
    expected_total_weight = 900.0
    actual_total_weight = sum(dp.total_weight for dp in input_data.delivery_points)
    tr.assert_equal(actual_total_weight, expected_total_weight, "总订单重量")
    
    expected_total_capacity = 4500.0
    actual_total_capacity = sum(v.max_weight for v in input_data.vehicles)
    tr.assert_equal(actual_total_capacity, expected_total_capacity, "车辆总容量")
    
    actual_capacity_ratio = actual_total_capacity / actual_total_weight * 100
    tr.assert_greater(actual_capacity_ratio, 100.0, f"容量充足率 ({actual_capacity_ratio:.1f}% > 100%)")
    
    expected_max_dp_weight = 400.0  # 望京配送点
    actual_max_dp_weight = max(dp.total_weight for dp in input_data.delivery_points)
    tr.assert_equal(actual_max_dp_weight, expected_max_dp_weight, "最大单配送点重量")
    
    expected_min_vehicle = 1000.0  # 小型货车A
    actual_min_vehicle = min(v.max_weight for v in input_data.vehicles)
    tr.assert_equal(actual_min_vehicle, expected_min_vehicle, "最小车辆容量")
    
    # 关键验证：配送点可拆分性（最大配送点重量 < 最小车辆容量）
    tr.assert_less_or_equal(
        actual_max_dp_weight, 
        actual_min_vehicle, 
        f"配送点可拆分性 ({actual_max_dp_weight}kg <= {actual_min_vehicle}kg)"
    )
    
    tr.print_result()
    
    # --- 规划结果验证 ---
    planner = RoutePlanner(input_data)
    result = planner.plan()
    
    tr2 = TestResult("1.2 规划结果验证")
    
    tr2.add_info(f"使用车辆数: {result.total_vehicles_used}")
    tr2.add_info(f"总里程: {result.total_distance_km:.2f} km")
    
    # 验证无未分配订单
    tr2.assert_equal(len(result.unassigned_orders), 0, "无未分配订单")
    tr2.assert_equal(len(result.unassigned_delivery_points), 0, "无未分配配送点")
    
    # 验证每条路线
    for route in result.routes:
        tr2.add_info(f"  - {route.vehicle.name}: 载重 {route.total_weight:.0f}kg, 利用率 {route.weight_utilization*100:.1f}%")
    
    tr2.print_result()
    
    # --- 风险验证 ---
    tr3 = TestResult("1.3 风险验证（正常场景应无高风险）")
    
    # 检查高风险
    high_risks = [r for r in result.risks if r.get("severity") == "high"]
    tr3.assert_equal(len(high_risks), 0, f"高风险数量 (预期: 0, 实际: {len(high_risks)})")
    
    # 检查超载风险类型
    overload_risks = [r for r in result.risks if "车辆超载" in str(r.get("type", ""))]
    severe_overload = [r for r in overload_risks if r.get("severity") in ["high", "medium"]]
    tr3.assert_equal(len(severe_overload), 0, f"严重超载风险数量 (预期: 0, 实际: {len(severe_overload)})")
    
    # 检查时间窗违规
    tw_violations = [r for r in result.risks if "时间窗" in str(r.get("type", ""))]
    tr3.assert_equal(len(tw_violations), 0, f"时间窗违规数量 (预期: 0, 实际: {len(tw_violations)})")
    
    # 检查每条路线的实际载重
    for route in result.routes:
        tr3.assert_less_or_equal(
            route.weight_utilization, 
            1.0, 
            f"{route.vehicle.name} 载重利用率 ({route.weight_utilization*100:.1f}% <= 100%)"
        )
    
    # 检查时间窗满足情况
    for route in result.routes:
        for stop in route.stops:
            has_tw_violation = RiskType.TIME_WINDOW_VIOLATION in stop.risks
            dp_name = stop.delivery_point.name
            if stop.arrival_time and stop.delivery_point.default_time_window:
                tw = stop.delivery_point.default_time_window
                arrival_str = stop.arrival_time.strftime("%H:%M")
                tw_str = str(tw)
                
                # 检查到达时间是否在时间窗内
                arrival_mins = TimeUtils.time_to_minutes(stop.arrival_time)
                tw_end_mins = TimeUtils.time_to_minutes(tw.end)
                
                tr3.assert_less_or_equal(
                    arrival_mins,
                    tw_end_mins,
                    f"{dp_name} 到达时间 ({arrival_str}) <= 时间窗结束 ({tw.end.strftime('%H:%M')})"
                )
    
    tr3.print_result()
    
    # 低风险检查（正常场景可能有利用率低的低风险）
    tr4 = TestResult("1.4 低风险检查（正常场景可能存在）")
    low_risks = [r for r in result.risks if r.get("severity") == "low"]
    tr4.add_info(f"低风险数量: {len(low_risks)}")
    for r in low_risks:
        tr4.add_info(f"  - [{r.get('type')}] {r.get('details', '')}")
    tr4.messages.append("  ℹ 低风险可接受，仅作优化建议")
    tr4.print_result()
    
    return all([t.passed for t in [tr, tr2, tr3]])


# ========================================
# 测试2: 超载场景验证
# ========================================

def test_overload_scenario():
    print_header("测试2: 超载场景验证")
    
    input_data = create_overload_test_input()
    
    tr = TestResult("2.1 输入数据验证")
    
    expected_order_weight = 2500.0
    actual_order_weight = sum(dp.total_weight for dp in input_data.delivery_points)
    tr.assert_equal(actual_order_weight, expected_order_weight, "订单重量")
    
    expected_vehicle_capacity = 2000.0
    actual_vehicle_capacity = sum(v.max_weight for v in input_data.vehicles)
    tr.assert_equal(actual_vehicle_capacity, expected_vehicle_capacity, "车辆容量")
    
    expected_overload_ratio = 25.0  # (2500-2000)/2000 * 100 = 25%
    actual_overload_ratio = (actual_order_weight - actual_vehicle_capacity) / actual_vehicle_capacity * 100
    tr.assert_equal(actual_overload_ratio, expected_overload_ratio, f"超载比例 ({actual_overload_ratio:.0f}%)")
    
    tr.print_result()
    
    # 规划
    planner = RoutePlanner(input_data)
    result = planner.plan()
    
    tr2 = TestResult("2.2 超载风险检测验证")
    
    tr2.add_info(f"总载重: {result.routes[0].total_weight:.0f} kg")
    tr2.add_info(f"车辆容量: {result.routes[0].vehicle.max_weight:.0f} kg")
    tr2.add_info(f"实际利用率: {result.routes[0].weight_utilization*100:.1f}%")
    
    # 检查是否有超载风险
    overload_risks = [
        r for r in result.risks 
        if "超载" in str(r.get("type", ""))
    ]
    tr2.assert_greater(len(overload_risks), 0, f"检测到超载风险 (数量: {len(overload_risks)})")
    
    # 检查风险是否包含车辆信息
    for risk in overload_risks:
        vehicle = risk.get("vehicle", "N/A")
        if vehicle != "N/A":
            tr2.add_info(f"  ✓ 风险包含车辆名称: {vehicle}")
        
        current = risk.get("current_value")
        if current is not None:
            tr2.add_info(f"  ✓ 风险包含实际载重: {current} kg")
        
        threshold = risk.get("threshold_value")
        if threshold is not None:
            tr2.add_info(f"  ✓ 风险包含容量阈值: {threshold} kg")
        
        details = risk.get("details", "")
        if "%" in details or "超载" in details or "超出" in details:
            tr2.add_info(f"  ✓ 风险详情包含超载信息: {details}")
    
    tr2.print_result()
    
    # 验证超载比例计算
    tr3 = TestResult("2.3 超载比例计算验证")
    
    expected_utilization = 1.25  # 125%
    actual_utilization = result.routes[0].weight_utilization
    tr3.assert_equal(actual_utilization, expected_utilization, f"载重利用率 ({actual_utilization*100:.0f}%)")
    
    # 验证车辆利用率计算
    for route in result.routes:
        manual_utilization = route.total_weight / route.vehicle.max_weight
        tr3.assert_equal(
            route.weight_utilization,
            manual_utilization,
            f"{route.vehicle.name} 利用率计算正确"
        )
    
    tr3.print_result()
    
    # 验证风险等级
    tr4 = TestResult("2.4 风险等级验证（超载25%应为高风险）")
    
    high_risks = [r for r in result.risks if r.get("severity") == "high"]
    tr4.assert_greater(len(high_risks), 0, f"检测到高风险 (数量: {len(high_risks)})")
    
    for r in high_risks:
        tr4.add_info(f"  - [{r.get('severity')}] {r.get('type')}: {r.get('details', '')}")
    
    tr4.print_result()
    
    return tr.passed and len(overload_risks) > 0


# ========================================
# 测试3: 时间窗违规场景验证
# ========================================

def test_time_window_scenario():
    print_header("测试3: 时间窗违规场景验证")
    
    input_data = create_time_window_violation_input()
    
    tr = TestResult("3.1 输入数据验证")
    
    tr.add_info(f"仓库最早出库: {input_data.warehouse.earliest_departure}")
    
    dp = input_data.delivery_points[0]
    tw = dp.default_time_window
    tr.add_info(f"配送点时间窗: {tw}")
    tr.add_info(f"平均速度: {input_data.avg_speed_kmh} km/h")
    
    # 计算距离
    warehouse = input_data.warehouse
    distance = DistanceCalculator.distance_between(warehouse, dp)
    tr.add_info(f"两点距离: {distance:.2f} km")
    
    # 计算行驶时间
    travel_time_min = (distance / input_data.avg_speed_kmh) * 60
    tr.add_info(f"预计行驶时间: {travel_time_min:.0f} 分钟")
    
    # 计算预计到达时间
    departure_mins = TimeUtils.time_to_minutes(input_data.warehouse.earliest_departure)
    arrival_mins = departure_mins + travel_time_min
    arrival_time = TimeUtils.minutes_to_time(arrival_mins)
    tr.add_info(f"预计到达时间: {arrival_time.strftime('%H:%M')}")
    
    # 时间窗结束
    tw_end_mins = TimeUtils.time_to_minutes(tw.end)
    tr.add_info(f"时间窗结束: {tw.end.strftime('%H:%M')}")
    
    # 预计迟到
    expected_late_mins = max(0, arrival_mins - tw_end_mins)
    tr.add_info(f"预计迟到: {expected_late_mins:.0f} 分钟")
    
    tr.print_result()
    
    # 规划
    planner = RoutePlanner(input_data)
    result = planner.plan()
    
    tr2 = TestResult("3.2 时间窗违规检测验证")
    
    # 获取到达时间
    route = result.routes[0]
    stop = route.stops[0]
    
    if stop.arrival_time:
        actual_arrival = stop.arrival_time
        actual_arrival_mins = TimeUtils.time_to_minutes(actual_arrival)
        
        tr2.add_info(f"实际到达时间: {actual_arrival.strftime('%H:%M')}")
        
        # 检查是否有时间窗违规
        tw_violations = [
            r for r in result.risks 
            if "时间窗" in str(r.get("type", ""))
        ]
        tr2.assert_greater(len(tw_violations), 0, f"检测到时间窗违规 (数量: {len(tw_violations)})")
        
        # 检查站点风险
        if RiskType.TIME_WINDOW_VIOLATION in stop.risks:
            tr2.add_info("  ✓ 站点标记有时间窗违规风险")
        
        # 验证迟到分钟数
        tw = stop.delivery_point.default_time_window
        if tw:
            actual_late = TimeUtils.get_late_minutes(actual_arrival, tw.end)
            tr2.assert_greater(actual_late, 0, f"计算迟到分钟数: {actual_late:.0f} 分钟")
            
            tr2.add_info(f"  时间窗结束: {tw.end.strftime('%H:%M')}")
            tr2.add_info(f"  实际到达: {actual_arrival.strftime('%H:%M')}")
            tr2.add_info(f"  迟到: {actual_late:.0f} 分钟")
    
    tr2.print_result()
    
    # 风险详情验证
    tr3 = TestResult("3.3 风险详情验证")
    
    tw_violations = [r for r in result.risks if "时间窗" in str(r.get("type", ""))]
    
    for risk in tw_violations:
        tr3.add_info(f"风险类型: {risk.get('type')}")
        tr3.add_info(f"严重程度: {risk.get('severity')}")
        
        if risk.get("vehicle"):
            tr3.add_info(f"关联车辆: {risk.get('vehicle')}")
        
        if risk.get("delivery_point"):
            tr3.add_info(f"关联配送点: {risk.get('delivery_point')}")
        
        if risk.get("details"):
            tr3.add_info(f"详细信息: {risk.get('details')}")
        
        if risk.get("arrival_time"):
            tr3.add_info(f"到达时间: {risk.get('arrival_time')}")
        
        if risk.get("time_window"):
            tr3.add_info(f"时间窗: {risk.get('time_window')}")
        
        if risk.get("late_minutes") is not None:
            tr3.add_info(f"迟到分钟数: {risk.get('late_minutes')}")
        
        if risk.get("suggestion"):
            tr3.add_info(f"优化建议: {risk.get('suggestion')}")
    
    tr3.messages.append("  ℹ 风险详情包含关键信息")
    tr3.print_result()
    
    return tr.passed and len(tw_violations) > 0


# ========================================
# 测试4: 路线优化验证（最近邻排序）
# ========================================

def test_route_optimization():
    print_header("测试4: 路线优化验证（最近邻排序）")
    
    input_data = create_detour_test_input()
    
    # 获取配送点
    warehouse = input_data.warehouse
    delivery_points = input_data.delivery_points
    
    tr = TestResult("4.1 场景数据验证")
    
    tr.add_info(f"配送点数量: {len(delivery_points)}")
    for dp in delivery_points:
        dist = DistanceCalculator.distance_between(warehouse, dp)
        tr.add_info(f"  - {dp.name}: 距仓库 {dist:.2f} km")
    
    tr.print_result()
    
    # 手动计算原始顺序（按输入顺序）和最近邻顺序的距离
    tr2 = TestResult("4.2 路线距离对比验证")
    
    all_locations = [warehouse] + delivery_points
    distance_matrix = DistanceCalculator.calculate_distance_matrix(all_locations)
    
    # 原始顺序（输入顺序）
    original_order = delivery_points.copy()
    
    # 计算原始顺序的总距离
    def calculate_total_distance(order: List, include_return: bool = True) -> float:
        if not order:
            return 0.0
        
        total = distance_matrix[(warehouse.id, order[0].id)]
        for i in range(len(order) - 1):
            total += distance_matrix[(order[i].id, order[i+1].id)]
        if include_return:
            total += distance_matrix[(order[-1].id, warehouse.id)]
        return total
    
    original_distance = calculate_total_distance(original_order)
    tr2.add_info(f"原始顺序距离: {original_distance:.2f} km")
    tr2.add_info(f"  顺序: {[p.name for p in original_order]}")
    
    # 最近邻优化后的顺序
    optimized_order = RouteMetrics.nearest_neighbor_heuristic(
        warehouse,
        delivery_points,
        distance_matrix
    )
    optimized_distance = calculate_total_distance(optimized_order)
    tr2.add_info(f"优化后距离: {optimized_distance:.2f} km")
    tr2.add_info(f"  顺序: {[p.name for p in optimized_order]}")
    
    # 关键验证：优化后的距离不应比原始顺序更差
    tr2.assert_less_or_equal(
        optimized_distance,
        original_distance,
        f"优化后距离 <= 原始距离 ({optimized_distance:.2f} <= {original_distance:.2f})"
    )
    
    # 计算改善率
    if original_distance > 0:
        improvement = (original_distance - optimized_distance) / original_distance * 100
        tr2.add_info(f"距离改善率: {improvement:.1f}%")
        tr2.assert_greater(improvement, -0.001, f"改善率 >= 0% (实际: {improvement:.1f}%)")
    
    tr2.print_result()
    
    # 验证不同起始点的最近邻
    tr3 = TestResult("4.3 多起始点最近邻验证")
    
    # 尝试所有可能的起始点，取最优
    best_distance = float('inf')
    best_order = None
    
    for start_point in delivery_points:
        remaining = [p for p in delivery_points if p.id != start_point.id]
        order = [start_point] + RouteMetrics.nearest_neighbor_heuristic(
            start_point, remaining, distance_matrix
        )
        dist = calculate_total_distance(order)
        
        if dist < best_distance:
            best_distance = dist
            best_order = order
        
        tr3.add_info(f"起始点 {start_point.name}: 距离 {dist:.2f} km")
    
    tr3.add_info(f"最优距离: {best_distance:.2f} km")
    tr3.add_info(f"最优顺序: {[p.name for p in best_order]}")
    
    tr3.print_result()
    
    # 完整规划测试
    tr4 = TestResult("4.4 完整规划路线优化验证")
    
    planner = RoutePlanner(input_data)
    result = planner.plan()
    
    route = result.routes[0]
    actual_order = [stop.delivery_point for stop in route.stops]
    actual_distance = route.total_distance_km
    
    tr4.add_info(f"规划路线顺序: {[p.name for p in actual_order]}")
    tr4.add_info(f"规划路线总距离: {actual_distance:.2f} km")
    
    # 验证路线合理性
    tr4.assert_greater(len(route.stops), 0, "路线包含配送点")
    tr4.assert_greater(actual_distance, 0, "路线距离大于0")
    
    # 绕路检测
    detour_detector = DetourDetector(input_data)
    detour_risks = detour_detector.detect_detour(route)
    
    if detour_risks:
        for risk in detour_risks:
            tr4.add_info(f"  检测到绕路风险: {risk.details}")
    else:
        tr4.add_info("  ✓ 无明显绕路")
    
    tr4.print_result()
    
    return optimized_distance <= original_distance


# ========================================
# 测试5: 车辆利用率和总里程计算验证
# ========================================

def test_utilization_and_distance():
    print_header("测试5: 车辆利用率和总里程计算验证")
    
    input_data = create_normal_scenario_input()
    planner = RoutePlanner(input_data)
    result = planner.plan()
    
    tr = TestResult("5.1 车辆利用率计算验证")
    
    for route in result.routes:
        tr.add_info(f"\n  车辆: {route.vehicle.name}")
        
        # 手动计算利用率
        manual_weight_util = route.total_weight / route.vehicle.max_weight
        tr.assert_equal(
            route.weight_utilization,
            manual_weight_util,
            f"载重利用率计算正确 ({route.weight_utilization*100:.1f}%)"
        )
        
        tr.add_info(f"    实际载重: {route.total_weight:.0f} kg")
        tr.add_info(f"    车辆容量: {route.vehicle.max_weight:.0f} kg")
        tr.add_info(f"    利用率: {route.weight_utilization*100:.1f}%")
        
        # 体积利用率（如果有）
        if route.vehicle.max_volume and route.total_volume:
            manual_volume_util = route.total_volume / route.vehicle.max_volume
            tr.assert_equal(
                route.volume_utilization,
                manual_volume_util,
                f"体积利用率计算正确 ({route.volume_utilization*100:.1f}%)"
            )
    
    tr.print_result()
    
    # 总里程计算验证
    tr2 = TestResult("5.2 总里程计算验证")
    
    # 手动计算各路线距离之和
    manual_total = sum(route.total_distance_km for route in result.routes)
    
    tr2.assert_equal(
        result.total_distance_km,
        manual_total,
        f"总里程计算正确 ({result.total_distance_km:.2f} km)"
    )
    
    tr2.add_info(f"  路线1: {result.routes[0].total_distance_km:.2f} km")
    if len(result.routes) > 1:
        tr2.add_info(f"  路线2: {result.routes[1].total_distance_km:.2f} km")
    if len(result.routes) > 2:
        tr2.add_info(f"  路线3: {result.routes[2].total_distance_km:.2f} km")
    tr2.add_info(f"  合计: {manual_total:.2f} km")
    
    tr2.print_result()
    
    # 各段距离累加验证
    tr3 = TestResult("5.3 路线分段距离累加验证")
    
    for route in result.routes:
        if not route.stops:
            continue
        
        # 计算各段距离之和（不含返程）
        segments_sum = sum(stop.distance_from_previous_km for stop in route.stops)
        
        tr3.add_info(f"\n  {route.vehicle.name}:")
        tr3.add_info(f"    各段距离之和: {segments_sum:.2f} km")
        tr3.add_info(f"    路线总距离: {route.total_distance_km:.2f} km")
        tr3.add_info(f"    (差值包含返程距离)")
        
        # 验证各段距离已正确设置
        for i, stop in enumerate(route.stops):
            tr3.assert_greater(
                stop.distance_from_previous_km,
                -0.001,
                f"站点 {i+1} 距离设置正确 ({stop.distance_from_previous_km:.2f} km)"
            )
    
    tr3.print_result()
    
    return tr.passed and tr2.passed


# ========================================
# 主测试运行器
# ========================================

def run_all_tests():
    print("\n" + "=" * 70)
    print("  配送路线规划工具 - 详细逐项验证测试")
    print("=" * 70)
    
    results = []
    
    # 测试1: 正常场景
    results.append(("正常场景验证", test_normal_scenario()))
    
    # 测试2: 超载场景
    results.append(("超载场景验证", test_overload_scenario()))
    
    # 测试3: 时间窗场景
    results.append(("时间窗违规验证", test_time_window_scenario()))
    
    # 测试4: 路线优化
    results.append(("路线优化验证", test_route_optimization()))
    
    # 测试5: 利用率和里程计算
    results.append(("利用率和里程计算", test_utilization_and_distance()))
    
    # 汇总
    print("\n" + "=" * 70)
    print("  测试汇总")
    print("=" * 70)
    
    passed_count = sum(1 for _, passed in results if passed)
    total_count = len(results)
    
    print(f"\n总测试数: {total_count}")
    print(f"通过: {passed_count}")
    print(f"失败: {total_count - passed_count}")
    
    print("\n详细结果:")
    for name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {status}: {name}")
    
    if passed_count == total_count:
        print("\n" + "=" * 70)
        print("  所有测试通过！ ✓")
        print("=" * 70)
    else:
        print("\n" + "=" * 70)
        print("  部分测试失败，请检查问题。")
        print("=" * 70)
    
    return passed_count == total_count


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
