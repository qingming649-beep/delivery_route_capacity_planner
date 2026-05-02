#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""快速测试正常场景"""

from sample_data import create_normal_scenario_input
from validator import RoutePlanner, PlanningValidator

input_data = create_normal_scenario_input()
planner = RoutePlanner(input_data)
result = planner.plan()

print('=' * 60)
print('正常场景测试')
print('=' * 60)

total_order_weight = sum(dp.total_weight for dp in input_data.delivery_points)
total_vehicle_capacity = sum(v.max_weight for v in input_data.vehicles)

print(f'\n容量分析:')
print(f'  总订单重量: {total_order_weight} kg')
print(f'  车辆总容量: {total_vehicle_capacity} kg')
print(f'  容量充足率: {(total_vehicle_capacity / total_order_weight * 100):.1f}%')

print(f'\n规划结果:')
print(f'  使用车辆数: {result.total_vehicles_used}')
print(f'  总里程: {result.total_distance_km:.2f} km')

print(f'\n各路线详情:')
for route in result.routes:
    print(f'\n  {route.vehicle.name}:')
    print(f'    载重: {route.total_weight:.1f} kg / {route.vehicle.max_weight:.1f} kg')
    print(f'    利用率: {route.weight_utilization*100:.1f}%')
    print(f'    配送点数: {len(route.stops)}')
    
    for stop in route.stops:
        arrival = stop.arrival_time.strftime('%H:%M') if stop.arrival_time else 'N/A'
        tw = stop.delivery_point.default_time_window
        has_risk = ' ⚠️时间窗违规' if stop.risks else ''
        print(f'      - {stop.delivery_point.name}: 到达{arrival}, 时间窗{tw}{has_risk}')

print()
validation = PlanningValidator.validate_routes(result)
summary = PlanningValidator.generate_summary(validation)
print(f'验证结果:')
print(f'  总测试: {summary["total_tests"]}')
print(f'  通过: {summary["passed"]}')
print(f'  警告: {summary["warned"]}')
print(f'  失败: {summary["failed"]}')

if result.risks:
    print(f'\n风险列表:')
    for risk in result.risks:
        severity = risk.get('severity', 'low')
        rtype = risk.get('type', '未知')
        details = risk.get('details', '')
        print(f'  [{severity}] {rtype}: {details}')
else:
    print(f'\n✓ 无风险检测')

print()
if summary['failed'] == 0:
    print('✓ 正常场景测试通过！')
else:
    print('✗ 存在问题需要检查')
