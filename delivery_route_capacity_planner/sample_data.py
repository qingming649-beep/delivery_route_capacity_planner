from datetime import time
from typing import List

from models import (
    Warehouse, DeliveryPoint, Order, Vehicle,
    TimeWindow, PlanningInput
)


def create_warehouse() -> Warehouse:
    return Warehouse(
        id="WH001",
        name="北京朝阳仓库",
        latitude=39.9200,
        longitude=116.4600,
        earliest_departure=time(8, 0),
        latest_return=time(18, 0)
    )


def create_normal_scenario_delivery_points() -> List[DeliveryPoint]:
    """
    正常场景配送点：
    - 单个配送点重量均不超过最小车辆容量(1000kg)
    - 时间窗设计确保可满足
    - 配送点位置合理分布，路线不会过度绕路
    
    总重量：900 kg
    车辆容量：1000+1500+2000 = 4500 kg (充足)
    """
    points = []
    
    dp1 = DeliveryPoint(
        id="DP001",
        name="国贸配送点-近",
        latitude=39.9100,
        longitude=116.4600,
        default_time_window=TimeWindow(time(9, 0), time(12, 0))
    )
    dp1.add_order(Order(
        id="ORD001",
        delivery_point_id="DP001",
        weight=300.0,
        volume=1.5,
        priority=1,
        service_duration_minutes=20.0
    ))
    points.append(dp1)
    
    dp2 = DeliveryPoint(
        id="DP002",
        name="三里屯配送点-东",
        latitude=39.9400,
        longitude=116.4500,
        default_time_window=TimeWindow(time(9, 30), time(11, 30))
    )
    dp2.add_order(Order(
        id="ORD002",
        delivery_point_id="DP002",
        weight=200.0,
        volume=1.0,
        priority=1,
        service_duration_minutes=15.0
    ))
    points.append(dp2)
    
    dp3 = DeliveryPoint(
        id="DP003",
        name="望京配送点-北",
        latitude=40.0000,
        longitude=116.4800,
        default_time_window=TimeWindow(time(14, 0), time(17, 0))
    )
    dp3.add_order(Order(
        id="ORD003",
        delivery_point_id="DP003",
        weight=400.0,
        volume=2.0,
        priority=1,
        service_duration_minutes=25.0
    ))
    points.append(dp3)
    
    return points


def create_normal_scenario_vehicles() -> List[Vehicle]:
    """
    正常场景车辆：
    - 车辆容量充足
    - 足以装载所有配送点
    """
    vehicles = []
    
    vehicles.append(Vehicle(
        id="VH001",
        name="小型货车A",
        max_weight=1000.0,
        max_volume=5.0,
        fixed_cost=120.0,
        cost_per_km=1.8,
        available=True
    ))
    
    vehicles.append(Vehicle(
        id="VH002",
        name="厢式货车B",
        max_weight=1500.0,
        max_volume=8.0,
        fixed_cost=180.0,
        cost_per_km=2.2,
        available=True
    ))
    
    vehicles.append(Vehicle(
        id="VH003",
        name="厢式货车C",
        max_weight=2000.0,
        max_volume=10.0,
        fixed_cost=200.0,
        cost_per_km=2.5,
        available=True
    ))
    
    return vehicles


def create_normal_scenario_input() -> PlanningInput:
    """
    ✅ 真正的正常场景：
    - 车辆总容量(4500kg) >> 订单总重量(900kg)
    - 单个配送点最大重量(400kg) < 最小车辆容量(1000kg)
    - 时间窗设计：早班(9-12)和晚班(14-17)分开，避免时间冲突
    - 配送点距离较近，路线不会绕路
    - 预期结果：无超载、无时间窗违规、低风险
    """
    return PlanningInput(
        warehouse=create_warehouse(),
        delivery_points=create_normal_scenario_delivery_points(),
        vehicles=create_normal_scenario_vehicles(),
        avg_speed_kmh=40.0,
        depot_service_time_minutes=30.0
    )


def create_old_problematic_sample_input() -> PlanningInput:
    """
    ⚠️ 旧的有问题的"基础场景"：
    - 总订单重量4050kg，车辆总容量4500kg(理论够)
    - 但配送点不可拆分，导致分配困难
    - 用于对比测试，不作为默认正常场景
    """
    warehouse = create_warehouse()
    
    points = []
    
    dp1 = DeliveryPoint(
        id="DP_OLD001",
        name="望京配送点A(800kg)",
        latitude=40.0000,
        longitude=116.4800,
        default_time_window=TimeWindow(time(9, 0), time(12, 0))
    )
    dp1.add_order(Order(id="O1", delivery_point_id="DP_OLD001", weight=500.0, volume=2.5, service_duration_minutes=20.0))
    dp1.add_order(Order(id="O2", delivery_point_id="DP_OLD001", weight=300.0, volume=1.2, service_duration_minutes=15.0))
    points.append(dp1)
    
    dp2 = DeliveryPoint(
        id="DP_OLD002",
        name="国贸配送点B(800kg)",
        latitude=39.9100,
        longitude=116.4600,
        default_time_window=TimeWindow(time(10, 0), time(14, 0))
    )
    dp2.add_order(Order(id="O3", delivery_point_id="DP_OLD002", weight=800.0, volume=3.0, service_duration_minutes=30.0))
    points.append(dp2)
    
    dp3 = DeliveryPoint(
        id="DP_OLD003",
        name="三里屯配送点C(200kg)",
        latitude=39.9400,
        longitude=116.4500,
        default_time_window=TimeWindow(time(9, 30), time(11, 30))
    )
    dp3.add_order(Order(id="O4", delivery_point_id="DP_OLD003", weight=200.0, volume=1.0, service_duration_minutes=15.0))
    points.append(dp3)
    
    dp4 = DeliveryPoint(
        id="DP_OLD004",
        name="中关村配送点D(1000kg)",
        latitude=39.9800,
        longitude=116.3100,
        default_time_window=TimeWindow(time(14, 0), time(18, 0))
    )
    dp4.add_order(Order(id="O5", delivery_point_id="DP_OLD004", weight=600.0, volume=2.8, service_duration_minutes=25.0))
    dp4.add_order(Order(id="O6", delivery_point_id="DP_OLD004", weight=400.0, volume=1.5, service_duration_minutes=20.0))
    points.append(dp4)
    
    dp5 = DeliveryPoint(
        id="DP_OLD005",
        name="五道口配送点E(350kg)",
        latitude=40.0000,
        longitude=116.3400,
        default_time_window=TimeWindow(time(13, 0), time(17, 0))
    )
    dp5.add_order(Order(id="O7", delivery_point_id="DP_OLD005", weight=350.0, volume=1.8, service_duration_minutes=18.0))
    points.append(dp5)
    
    dp6 = DeliveryPoint(
        id="DP_OLD006",
        name="亦庄配送点F(900kg)",
        latitude=39.7800,
        longitude=116.5100,
        default_time_window=TimeWindow(time(9, 0), time(12, 0))
    )
    dp6.add_order(Order(id="O8", delivery_point_id="DP_OLD006", weight=900.0, volume=4.0, service_duration_minutes=35.0))
    points.append(dp6)
    
    vehicles = [
        Vehicle(id="VH1", name="厢式货车A", max_weight=2000.0, max_volume=10.0, fixed_cost=200.0, cost_per_km=2.5),
        Vehicle(id="VH2", name="厢式货车B", max_weight=1500.0, max_volume=8.0, fixed_cost=180.0, cost_per_km=2.2),
        Vehicle(id="VH3", name="小型货车C", max_weight=1000.0, max_volume=5.0, fixed_cost=120.0, cost_per_km=1.8)
    ]
    
    return PlanningInput(
        warehouse=warehouse,
        delivery_points=points,
        vehicles=vehicles,
        avg_speed_kmh=40.0,
        depot_service_time_minutes=30.0
    )


def create_overload_test_input() -> PlanningInput:
    """
    ❌ 超载测试场景：
    - 订单重量2500kg，车辆容量2000kg
    - 预期：检测到超载(+25%)，高风险
    - 验证：风险检测应识别具体车辆和超载比例
    """
    warehouse = create_warehouse()
    
    dp = DeliveryPoint(
        id="DP_TEST",
        name="测试配送点",
        latitude=39.9500,
        longitude=116.4800,
        default_time_window=TimeWindow(time(9, 0), time(12, 0))
    )
    dp.add_order(Order(
        id="ORD_TEST",
        delivery_point_id="DP_TEST",
        weight=2500.0,
        volume=15.0,
        priority=1,
        service_duration_minutes=30.0
    ))
    
    vehicle = Vehicle(
        id="VH_SMALL",
        name="小型测试车",
        max_weight=2000.0,
        max_volume=10.0,
        fixed_cost=100.0,
        cost_per_km=1.5,
        available=True
    )
    
    return PlanningInput(
        warehouse=warehouse,
        delivery_points=[dp],
        vehicles=[vehicle],
        avg_speed_kmh=40.0,
        depot_service_time_minutes=30.0
    )


def create_time_window_violation_input() -> PlanningInput:
    """
    ❌ 时间窗违规测试场景：
    - 仓库11:00出发，配送点时间窗 09:00-10:30
    - 距离约70km，速度30km/h，行驶约140分钟
    - 预计到达时间：11:00 + 140分钟 = 13:20
    - 时间窗结束：10:30
    - 迟到：约170分钟
    - 预期：检测到时间窗违规，计算具体迟到分钟数
    """
    warehouse = Warehouse(
        id="WH001",
        name="测试仓库",
        latitude=39.9200,
        longitude=116.4600,
        earliest_departure=time(11, 0),
        latest_return=time(18, 0)
    )
    
    dp = DeliveryPoint(
        id="DP_TW",
        name="时间窗测试点",
        latitude=40.1000,
        longitude=116.8000,
        default_time_window=TimeWindow(time(9, 0), time(10, 30))
    )
    dp.add_order(Order(
        id="ORD_TW",
        delivery_point_id="DP_TW",
        weight=500.0,
        volume=2.0,
        priority=1,
        service_duration_minutes=20.0
    ))
    
    vehicle = Vehicle(
        id="VH001",
        name="测试车",
        max_weight=1000.0,
        max_volume=5.0,
        fixed_cost=100.0,
        cost_per_km=1.5,
        available=True
    )
    
    return PlanningInput(
        warehouse=warehouse,
        delivery_points=[dp],
        vehicles=[vehicle],
        avg_speed_kmh=30.0,
        depot_service_time_minutes=30.0
    )


def create_detour_test_input() -> PlanningInput:
    """
    ⚠️ 绕路检测测试场景：
    - 三个配送点分布在仓库的东、西、北三个方向
    - 距离仓库各约17km（经度/纬度相差约0.1度）
    - 最优路线：仓库 -> 北 -> 东 -> 西 -> 仓库 或类似
    - 验证：最近邻排序后的路线距离不会比原始顺序更差
    """
    warehouse = Warehouse(
        id="WH001",
        name="中心仓库",
        latitude=39.9200,
        longitude=116.4600,
        earliest_departure=time(8, 0),
        latest_return=time(18, 0)
    )
    
    points = []
    
    dp_east = DeliveryPoint(
        id="DP_EAST",
        name="东边配送点",
        latitude=39.9200,
        longitude=116.5600,
        default_time_window=TimeWindow(time(9, 0), time(18, 0))
    )
    dp_east.add_order(Order(
        id="ORD_EAST",
        delivery_point_id="DP_EAST",
        weight=300.0,
        volume=1.0,
        priority=1,
        service_duration_minutes=15.0
    ))
    points.append(dp_east)
    
    dp_west = DeliveryPoint(
        id="DP_WEST",
        name="西边配送点",
        latitude=39.9200,
        longitude=116.3600,
        default_time_window=TimeWindow(time(9, 0), time(18, 0))
    )
    dp_west.add_order(Order(
        id="ORD_WEST",
        delivery_point_id="DP_WEST",
        weight=300.0,
        volume=1.0,
        priority=1,
        service_duration_minutes=15.0
    ))
    points.append(dp_west)
    
    dp_north = DeliveryPoint(
        id="DP_NORTH",
        name="北边配送点",
        latitude=40.0200,
        longitude=116.4600,
        default_time_window=TimeWindow(time(9, 0), time(18, 0))
    )
    dp_north.add_order(Order(
        id="ORD_NORTH",
        delivery_point_id="DP_NORTH",
        weight=300.0,
        volume=1.0,
        priority=1,
        service_duration_minutes=15.0
    ))
    points.append(dp_north)
    
    vehicle = Vehicle(
        id="VH001",
        name="测试货车",
        max_weight=2000.0,
        max_volume=10.0,
        fixed_cost=200.0,
        cost_per_km=2.0,
        available=True
    )
    
    return PlanningInput(
        warehouse=warehouse,
        delivery_points=points,
        vehicles=[vehicle],
        avg_speed_kmh=40.0,
        depot_service_time_minutes=30.0
    )


SCENARIO_INFO = {
    "normal": {
        "name": "正常场景",
        "description": "车辆充足、时间窗合理、无风险的标准场景",
        "expected": "无超载、无时间窗违规、低风险",
        "creator": create_normal_scenario_input
    },
    "overload": {
        "name": "超载测试场景",
        "description": "订单重量超过车辆容量",
        "expected": "检测到超载(+25%)，高风险",
        "creator": create_overload_test_input
    },
    "time_window": {
        "name": "时间窗违规场景",
        "description": "仓库出库时间晚于配送点时间窗",
        "expected": "检测到时间窗违规，计算迟到分钟数",
        "creator": create_time_window_violation_input
    },
    "detour": {
        "name": "绕路检测场景",
        "description": "配送点分布在不同方向",
        "expected": "最近邻排序优化路线距离",
        "creator": create_detour_test_input
    },
    "old_problematic": {
        "name": "旧的有问题场景",
        "description": "原'基础场景'，配送点不可拆分导致分配困难",
        "expected": "可能出现超载或分配问题",
        "creator": create_old_problematic_sample_input
    }
}


if __name__ == "__main__":
    print("="*60)
    print("配送路线规划工具 - 场景说明")
    print("="*60)
    print()
    
    for key, info in SCENARIO_INFO.items():
        print(f"【{info['name']}】")
        print(f"  描述: {info['description']}")
        print(f"  预期: {info['expected']}")
        print()
    
    print("="*60)
    print("正常场景数据预览")
    print("="*60)
    
    normal_input = create_normal_scenario_input()
    
    print(f"\n📦 仓库: {normal_input.warehouse.name}")
    print(f"   坐标: ({normal_input.warehouse.latitude}, {normal_input.warehouse.longitude})")
    print(f"   时间: {normal_input.warehouse.earliest_departure} - {normal_input.warehouse.latest_return}")
    
    total_weight = sum(dp.total_weight for dp in normal_input.delivery_points)
    total_capacity = sum(v.max_weight for v in normal_input.vehicles)
    
    print(f"\n📍 配送点 ({len(normal_input.delivery_points)} 个):")
    for dp in normal_input.delivery_points:
        print(f"   - {dp.name}: {dp.total_weight}kg, 时间窗: {dp.default_time_window}")
    
    print(f"\n🚚 车辆 ({len(normal_input.vehicles)} 辆):")
    for v in normal_input.vehicles:
        print(f"   - {v.name}: 载重 {v.max_weight}kg, 体积 {v.max_volume}m³")
    
    print(f"\n📊 容量分析:")
    print(f"   订单总重量: {total_weight} kg")
    print(f"   车辆总容量: {total_capacity} kg")
    print(f"   容量充足: {(total_capacity / total_weight * 100):.1f}%")
    print(f"   最大单配送点: {max(dp.total_weight for dp in normal_input.delivery_points)} kg")
    print(f"   最小车辆容量: {min(v.max_weight for v in normal_input.vehicles)} kg")
    print(f"   配送点可拆分性: 最大配送点重量 < 最小车辆容量 ✓")
