#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
配送路线和车辆容量规划工具
Delivery Route and Vehicle Capacity Planner
"""

import sys
import json
from typing import Dict, List, Any, Optional
from datetime import time
from dataclasses import dataclass, asdict

from models import (
    Warehouse, DeliveryPoint, Order, Vehicle,
    TimeWindow, PlanningInput, PlanningResult, VehicleRoute,
    RiskType
)
from validator import RoutePlanner, PlanningValidator, TestSuite
import sample_data
from sample_data import (
    create_normal_scenario_input,
    create_overload_test_input,
    create_time_window_violation_input,
    create_detour_test_input,
    create_old_problematic_sample_input
)


class OutputFormatter:
    @staticmethod
    def format_header(title: str, width: int = 70) -> str:
        lines = []
        lines.append("=" * width)
        lines.append(f"  {title}")
        lines.append("=" * width)
        return "\n".join(lines)
    
    @staticmethod
    def format_section(title: str) -> str:
        return f"\n--- {title} ---\n"
    
    @staticmethod
    def format_warehouse(warehouse: Warehouse) -> str:
        lines = []
        lines.append(f"📦 仓库信息:")
        lines.append(f"   名称: {warehouse.name}")
        lines.append(f"   坐标: ({warehouse.latitude:.4f}, {warehouse.longitude:.4f})")
        lines.append(f"   营业时间: {warehouse.earliest_departure.strftime('%H:%M')} - {warehouse.latest_return.strftime('%H:%M')}")
        return "\n".join(lines)
    
    @staticmethod
    def format_delivery_points(points: List[DeliveryPoint]) -> str:
        lines = []
        lines.append(f"\n📍 配送点信息 (共 {len(points)} 个):")
        for i, dp in enumerate(points, 1):
            lines.append(f"\n   {i}. {dp.name}")
            lines.append(f"      坐标: ({dp.latitude:.4f}, {dp.longitude:.4f})")
            lines.append(f"      订单数: {len(dp.orders)}")
            lines.append(f"      总重量: {dp.total_weight:.1f} kg")
            if dp.total_volume:
                lines.append(f"      总体积: {dp.total_volume:.2f} m³")
            if dp.default_time_window:
                lines.append(f"      默认时间窗: {dp.default_time_window}")
        return "\n".join(lines)
    
    @staticmethod
    def format_vehicles(vehicles: List[Vehicle]) -> str:
        lines = []
        lines.append(f"\n🚚 车辆信息 (共 {len(vehicles)} 辆):")
        for i, v in enumerate(vehicles, 1):
            status = "可用" if v.available else "不可用"
            lines.append(f"\n   {i}. {v.name} [{status}]")
            lines.append(f"      最大载重: {v.max_weight:.1f} kg")
            if v.max_volume:
                lines.append(f"      最大体积: {v.max_volume:.2f} m³")
            lines.append(f"      固定成本: ¥{v.fixed_cost:.0f}")
            lines.append(f"      公里成本: ¥{v.cost_per_km:.1f}/km")
        return "\n".join(lines)
    
    @staticmethod
    def format_planning_result(result: PlanningResult) -> str:
        lines = []
        
        lines.append(OutputFormatter.format_section("规划结果概览"))
        lines.append(f"📊 使用车辆数: {result.total_vehicles_used}")
        lines.append(f"📏 总行驶里程: {result.total_distance_km:.2f} km")
        
        if result.unassigned_orders:
            lines.append(f"\n⚠️  未分配订单: {len(result.unassigned_orders)} 个")
            for order in result.unassigned_orders:
                lines.append(f"   - 订单 {order.id}: {order.weight:.1f} kg")
        
        if result.unassigned_delivery_points:
            lines.append(f"\n⚠️  未分配配送点: {len(result.unassigned_delivery_points)} 个")
            for dp in result.unassigned_delivery_points:
                lines.append(f"   - {dp.name}")
        
        lines.append(OutputFormatter.format_section("详细路线"))
        
        for route_idx, route in enumerate(result.routes, 1):
            lines.append(f"\n{'─'*50}")
            lines.append(f"🚛 路线 {route_idx}: {route.vehicle.name}")
            lines.append(f"{'─'*50}")
            
            lines.append(f"\n   车辆信息:")
            lines.append(f"      最大载重: {route.vehicle.max_weight:.1f} kg")
            if route.vehicle.max_volume:
                lines.append(f"      最大体积: {route.vehicle.max_volume:.2f} m³")
            
            lines.append(f"\n   装载情况:")
            lines.append(f"      总重量: {route.total_weight:.1f} kg")
            weight_util = route.weight_utilization * 100
            weight_status = "⚠️" if weight_util > 100 else ("✅" if weight_util >= 30 else "💡")
            lines.append(f"      载重利用率: {weight_util:.1f}% {weight_status}")
            
            if route.vehicle.max_volume and route.total_volume:
                lines.append(f"      总体积: {route.total_volume:.2f} m³")
                volume_util = (route.volume_utilization or 0) * 100
                volume_status = "⚠️" if volume_util > 100 else "✅"
                lines.append(f"      体积利用率: {volume_util:.1f}% {volume_status}")
            
            lines.append(f"\n   路线指标:")
            lines.append(f"      配送点数: {len(route.stops)}")
            lines.append(f"      总里程: {route.total_distance_km:.2f} km")
            if route.total_time_minutes:
                hours = int(route.total_time_minutes // 60)
                minutes = int(route.total_time_minutes % 60)
                lines.append(f"      预计耗时: {hours}小时{minutes}分钟")
            if route.departure_time:
                lines.append(f"      预计出发: {route.departure_time.strftime('%H:%M')}")
            if route.return_time:
                lines.append(f"      预计返回: {route.return_time.strftime('%H:%M')}")
            
            lines.append(f"\n   配送顺序:")
            lines.append(f"      0. [仓库] 出发")
            
            for stop_idx, stop in enumerate(route.stops, 1):
                tw_info = ""
                if stop.risks:
                    for risk in stop.risks:
                        if risk == RiskType.TIME_WINDOW_VIOLATION:
                            tw_info = " ⚠️时间窗违规"
                            break
                
                arrival_info = ""
                if stop.arrival_time:
                    arrival_info = f" (到达: {stop.arrival_time.strftime('%H:%M')})"
                
                distance_info = ""
                if stop.distance_from_previous_km > 0:
                    distance_info = f" [+{stop.distance_from_previous_km:.1f}km]"
                
                lines.append(
                    f"      {stop_idx}. {stop.delivery_point.name}{arrival_info}"
                    f"{distance_info}{tw_info}"
                )
                lines.append(
                    f"         配送: {len(stop.orders)}个订单, "
                    f"{stop.total_weight:.1f}kg, 服务时长 {stop.delivery_point.total_service_time:.0f}分钟"
                )
            
            if route.stops:
                return_distance = 0.0
                for stop in route.stops:
                    return_distance += stop.distance_from_previous_km
                return_distance = route.total_distance_km - return_distance - route.stops[-1].distance_from_previous_km
                lines.append(f"      {len(route.stops)+1}. [仓库] 返回 [+~{return_distance:.1f}km]")
        
        if result.risks:
            lines.append(OutputFormatter.format_section("风险提示"))
            
            high_risks = [r for r in result.risks if r.get("severity") == "high"]
            medium_risks = [r for r in result.risks if r.get("severity") == "medium"]
            low_risks = [r for r in result.risks if r.get("severity") == "low"]
            
            for risk_list, marker, label in [
                (high_risks, "🔴", "高风险"),
                (medium_risks, "🟡", "中风险"),
                (low_risks, "🟢", "低风险")
            ]:
                for risk in risk_list:
                    lines.append(f"\n   {marker} [{label}] {risk.get('type', '未知')}")
                    if risk.get("vehicle"):
                        lines.append(f"      车辆: {risk.get('vehicle')}")
                    if risk.get("delivery_point"):
                        lines.append(f"      配送点: {risk.get('delivery_point')}")
                    if risk.get("details"):
                        lines.append(f"      详情: {risk.get('details')}")
                    if risk.get("suggestion"):
                        lines.append(f"      建议: {risk.get('suggestion')}")
        
        return "\n".join(lines)
    
    @staticmethod
    def format_json(result: PlanningResult, input_data: PlanningInput = None) -> str:
        output = {
            "summary": {
                "total_vehicles_used": result.total_vehicles_used,
                "total_distance_km": round(result.total_distance_km, 2),
                "has_risks": result.has_risks,
                "unassigned_orders_count": len(result.unassigned_orders),
                "unassigned_delivery_points_count": len(result.unassigned_delivery_points)
            },
            "routes": []
        }
        
        for route in result.routes:
            route_dict = {
                "vehicle": {
                    "id": route.vehicle.id,
                    "name": route.vehicle.name,
                    "max_weight": route.vehicle.max_weight,
                    "max_volume": route.vehicle.max_volume
                },
                "total_weight": route.total_weight,
                "total_volume": route.total_volume,
                "weight_utilization": round(route.weight_utilization, 4),
                "volume_utilization": round(route.volume_utilization, 4) if route.volume_utilization else None,
                "total_distance_km": round(route.total_distance_km, 2),
                "total_time_minutes": round(route.total_time_minutes, 1) if route.total_time_minutes else None,
                "departure_time": route.departure_time.strftime("%H:%M") if route.departure_time else None,
                "return_time": route.return_time.strftime("%H:%M") if route.return_time else None,
                "stops": []
            }
            
            for stop in route.stops:
                stop_dict = {
                    "delivery_point_id": stop.delivery_point.id,
                    "delivery_point_name": stop.delivery_point.name,
                    "latitude": stop.delivery_point.latitude,
                    "longitude": stop.delivery_point.longitude,
                    "order_count": len(stop.orders),
                    "total_weight": stop.total_weight,
                    "total_volume": stop.total_volume,
                    "distance_from_previous_km": round(stop.distance_from_previous_km, 2),
                    "time_from_previous_minutes": round(stop.time_from_previous_minutes, 1),
                    "arrival_time": stop.arrival_time.strftime("%H:%M") if stop.arrival_time else None,
                    "departure_time": stop.departure_time.strftime("%H:%M") if stop.departure_time else None,
                    "risks": [r.value for r in stop.risks]
                }
                route_dict["stops"].append(stop_dict)
            
            output["routes"].append(route_dict)
        
        if result.unassigned_orders:
            output["unassigned_orders"] = [
                {
                    "id": o.id,
                    "delivery_point_id": o.delivery_point_id,
                    "weight": o.weight,
                    "volume": o.volume,
                    "priority": o.priority,
                    "service_duration_minutes": o.service_duration_minutes
                }
                for o in result.unassigned_orders
            ]
        
        if result.risks:
            output["risks"] = result.risks
        
        if result.warnings:
            output["warnings"] = result.warnings
        
        return json.dumps(output, ensure_ascii=False, indent=2)


def print_help():
    help_text = """
配送路线和车辆容量规划工具
============================

使用方法:
  python main.py [命令] [选项]

命令:
  run              运行示例数据的路线规划 (默认)
  test             运行所有测试场景
  custom           使用自定义数据运行 (需要提供JSON文件)
  help             显示此帮助信息

选项:
  --json           输出JSON格式结果
  --no-color       禁用彩色输出
  --input=<文件>   指定自定义输入JSON文件 (用于custom命令)

示例:
  python main.py                    # 运行默认示例
  python main.py run                # 同上
  python main.py test               # 运行测试套件
  python main.py run --json         # 输出JSON格式
  python main.py custom --input=my_data.json  # 使用自定义数据

输入数据格式 (JSON):
  {
    "warehouse": {
      "id": "WH001",
      "name": "仓库名称",
      "latitude": 39.9200,
      "longitude": 116.4600,
      "earliest_departure": "08:00",
      "latest_return": "18:00"
    },
    "delivery_points": [
      {
        "id": "DP001",
        "name": "配送点A",
        "latitude": 40.0000,
        "longitude": 116.4800,
        "default_time_window": ["09:00", "12:00"],
        "orders": [
          {
            "id": "ORD001",
            "weight": 500.0,
            "volume": 2.5,
            "priority": 1,
            "service_duration_minutes": 20.0
          }
        ]
      }
    ],
    "vehicles": [
      {
        "id": "VH001",
        "name": "厢式货车A",
        "max_weight": 2000.0,
        "max_volume": 10.0,
        "fixed_cost": 200.0,
        "cost_per_km": 2.5
      }
    ],
    "avg_speed_kmh": 40.0,
    "depot_service_time_minutes": 30.0
  }
"""
    print(help_text)


def parse_time(time_str: str) -> time:
    parts = time_str.split(':')
    hour = int(parts[0])
    minute = int(parts[1]) if len(parts) > 1 else 0
    second = int(parts[2]) if len(parts) > 2 else 0
    return time(hour=hour, minute=minute, second=second)


def load_custom_input(file_path: str) -> PlanningInput:
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    warehouse_data = data.get("warehouse", {})
    warehouse = Warehouse(
        id=warehouse_data.get("id", "WH001"),
        name=warehouse_data.get("name", "仓库"),
        latitude=warehouse_data.get("latitude", 0.0),
        longitude=warehouse_data.get("longitude", 0.0),
        earliest_departure=parse_time(warehouse_data.get("earliest_departure", "08:00")),
        latest_return=parse_time(warehouse_data.get("latest_return", "18:00"))
    )
    
    delivery_points = []
    for dp_data in data.get("delivery_points", []):
        tw = None
        if dp_data.get("default_time_window"):
            tw_list = dp_data["default_time_window"]
            if len(tw_list) >= 2:
                tw = TimeWindow(
                    parse_time(tw_list[0]),
                    parse_time(tw_list[1])
                )
        
        dp = DeliveryPoint(
            id=dp_data.get("id", f"DP{len(delivery_points)+1:03d}"),
            name=dp_data.get("name", f"配送点{len(delivery_points)+1}"),
            latitude=dp_data.get("latitude", 0.0),
            longitude=dp_data.get("longitude", 0.0),
            default_time_window=tw
        )
        
        for order_data in dp_data.get("orders", []):
            order_tw = None
            if order_data.get("time_window"):
                tw_list = order_data["time_window"]
                if len(tw_list) >= 2:
                    order_tw = TimeWindow(
                        parse_time(tw_list[0]),
                        parse_time(tw_list[1])
                    )
            
            order = Order(
                id=order_data.get("id", f"ORD{len(dp.orders)+1:03d}"),
                delivery_point_id=dp.id,
                weight=order_data.get("weight", 0.0),
                volume=order_data.get("volume"),
                priority=order_data.get("priority", 1),
                time_window=order_tw,
                service_duration_minutes=order_data.get("service_duration_minutes", 15.0),
                special_requirements=order_data.get("special_requirements", [])
            )
            dp.add_order(order)
        
        delivery_points.append(dp)
    
    vehicles = []
    for v_data in data.get("vehicles", []):
        vehicle = Vehicle(
            id=v_data.get("id", f"VH{len(vehicles)+1:03d}"),
            name=v_data.get("name", f"车辆{len(vehicles)+1}"),
            max_weight=v_data.get("max_weight", 1000.0),
            max_volume=v_data.get("max_volume"),
            fixed_cost=v_data.get("fixed_cost", 0.0),
            cost_per_km=v_data.get("cost_per_km", 1.5),
            cost_per_hour=v_data.get("cost_per_hour"),
            available=v_data.get("available", True),
            special_abilities=v_data.get("special_abilities", [])
        )
        vehicles.append(vehicle)
    
    return PlanningInput(
        warehouse=warehouse,
        delivery_points=delivery_points,
        vehicles=vehicles,
        avg_speed_kmh=data.get("avg_speed_kmh", 40.0),
        depot_service_time_minutes=data.get("depot_service_time_minutes", 30.0)
    )


def run_planning(input_data: PlanningInput, output_json: bool = False):
    print(OutputFormatter.format_header("配送路线和车辆容量规划工具"))
    
    print(OutputFormatter.format_warehouse(input_data.warehouse))
    print(OutputFormatter.format_delivery_points(input_data.delivery_points))
    print(OutputFormatter.format_vehicles(input_data.vehicles))
    
    print(OutputFormatter.format_section("开始规划"))
    print("正在计算最优分配方案...")
    
    planner = RoutePlanner(input_data)
    result = planner.plan()
    
    if output_json:
        print("\n" + OutputFormatter.format_header("JSON格式输出"))
        print(OutputFormatter.format_json(result, input_data))
    else:
        print(OutputFormatter.format_planning_result(result))
    
    validation = PlanningValidator.validate_routes(result)
    summary = PlanningValidator.generate_summary(validation)
    
    print("\n" + "="*70)
    print("验证摘要")
    print("="*70)
    
    status_icon = "✅" if summary["overall_status"].value == "通过" else (
        "⚠️" if summary["overall_status"].value == "警告" else "❌"
    )
    print(f"\n总体状态: {status_icon} {summary['overall_status'].value}")
    print(f"测试结果: 通过={summary['passed']}, 警告={summary['warned']}, 失败={summary['failed']}")
    
    if summary["failed_tests"]:
        print(f"\n❌ 需要立即处理的问题:")
        for test in summary["failed_tests"]:
            print(f"   - {test.test_name}: {test.message}")
            if test.suggestion:
                print(f"     建议: {test.suggestion}")
    
    return result


def main():
    args = sys.argv[1:]
    
    command = "run"
    output_json = False
    input_file = None
    
    for arg in args:
        if arg.startswith("--"):
            if arg == "--json":
                output_json = True
            elif arg == "--no-color":
                pass
            elif arg.startswith("--input="):
                input_file = arg.split("=", 1)[1]
        elif arg in ["run", "test", "custom", "help"]:
            command = arg
        elif not arg.startswith("-"):
            command = arg
    
    if command == "help":
        print_help()
        return
    
    if command == "test":
        TestSuite.run_all_tests()
        return
    
    if command == "custom":
        if not input_file:
            print("错误: custom命令需要指定 --input=<文件> 参数")
            print_help()
            return
        
        try:
            input_data = load_custom_input(input_file)
        except Exception as e:
            print(f"错误: 无法加载输入文件 '{input_file}': {e}")
            return
    else:
        input_data = create_normal_scenario_input()
    
    run_planning(input_data, output_json)


if __name__ == "__main__":
    main()
