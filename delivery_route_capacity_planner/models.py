from dataclasses import dataclass, field
from typing import List, Optional
from datetime import time, datetime, timedelta
from enum import Enum


class RiskType(Enum):
    OVERLOAD = "车辆超载"
    TIME_WINDOW_VIOLATION = "时间窗无法满足"
    DETOUR = "路线绕远"
    INSUFFICIENT_VEHICLES = "车辆不足"
    ORDER_NOT_ASSIGNED = "订单未分配"


class TimeWindow:
    def __init__(self, start: time, end: time):
        self.start = start
        self.end = end
    
    def is_valid(self) -> bool:
        return self.start < self.end
    
    def duration_minutes(self) -> float:
        start_dt = datetime.combine(datetime.today(), self.start)
        end_dt = datetime.combine(datetime.today(), self.end)
        return (end_dt - start_dt).total_seconds() / 60
    
    def contains(self, check_time: time) -> bool:
        return self.start <= check_time <= self.end
    
    def __str__(self) -> str:
        return f"{self.start.strftime('%H:%M')} - {self.end.strftime('%H:%M')}"


@dataclass
class Location:
    id: str
    name: str
    latitude: float
    longitude: float
    
    def __str__(self) -> str:
        return f"{self.name} ({self.latitude:.4f}, {self.longitude:.4f})"


@dataclass
class Warehouse(Location):
    earliest_departure: time = field(default_factory=lambda: time(8, 0))
    latest_return: time = field(default_factory=lambda: time(18, 0))


@dataclass
class Order:
    id: str
    delivery_point_id: str
    weight: float
    volume: Optional[float] = None
    priority: int = 1
    time_window: Optional[TimeWindow] = None
    service_duration_minutes: float = 15.0
    special_requirements: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        if self.weight <= 0:
            raise ValueError(f"订单 {self.id} 重量必须大于0")
        if self.service_duration_minutes < 0:
            raise ValueError(f"订单 {self.id} 服务时长不能为负数")


@dataclass
class DeliveryPoint(Location):
    orders: List[Order] = field(default_factory=list)
    default_time_window: Optional[TimeWindow] = None
    
    @property
    def total_weight(self) -> float:
        return sum(order.weight for order in self.orders)
    
    @property
    def total_volume(self) -> Optional[float]:
        volumes = [order.volume for order in self.orders if order.volume is not None]
        return sum(volumes) if volumes else None
    
    @property
    def total_service_time(self) -> float:
        return sum(order.service_duration_minutes for order in self.orders)
    
    def add_order(self, order: Order):
        if order.delivery_point_id != self.id:
            raise ValueError(f"订单 {order.id} 不属于配送点 {self.id}")
        self.orders.append(order)


@dataclass
class Vehicle:
    id: str
    name: str
    max_weight: float
    max_volume: Optional[float] = None
    fixed_cost: float = 0.0
    cost_per_km: float = 1.5
    cost_per_hour: Optional[float] = None
    available: bool = True
    special_abilities: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        if self.max_weight <= 0:
            raise ValueError(f"车辆 {self.id} 载重必须大于0")
        if self.max_volume is not None and self.max_volume <= 0:
            raise ValueError(f"车辆 {self.id} 体积必须大于0")


@dataclass
class RouteStop:
    delivery_point: DeliveryPoint
    orders: List[Order]
    arrival_time: Optional[time] = None
    departure_time: Optional[time] = None
    distance_from_previous_km: float = 0.0
    time_from_previous_minutes: float = 0.0
    risks: List[RiskType] = field(default_factory=list)
    
    @property
    def total_weight(self) -> float:
        return sum(order.weight for order in self.orders)
    
    @property
    def total_volume(self) -> Optional[float]:
        volumes = [order.volume for order in self.orders if order.volume is not None]
        return sum(volumes) if volumes else None


@dataclass
class VehicleRoute:
    vehicle: Vehicle
    warehouse: Warehouse
    stops: List[RouteStop] = field(default_factory=list)
    total_distance_km: float = 0.0
    total_time_minutes: float = 0.0
    total_weight: float = 0.0
    total_volume: Optional[float] = None
    departure_time: Optional[time] = None
    return_time: Optional[time] = None
    risks: List[RiskType] = field(default_factory=list)
    
    @property
    def weight_utilization(self) -> float:
        if self.vehicle.max_weight <= 0:
            return 0.0
        return self.total_weight / self.vehicle.max_weight
    
    @property
    def volume_utilization(self) -> Optional[float]:
        if self.vehicle.max_volume is None or self.total_volume is None:
            return None
        if self.vehicle.max_volume <= 0:
            return 0.0
        return self.total_volume / self.vehicle.max_volume


@dataclass
class PlanningResult:
    routes: List[VehicleRoute] = field(default_factory=list)
    unassigned_orders: List[Order] = field(default_factory=list)
    unassigned_delivery_points: List[DeliveryPoint] = field(default_factory=list)
    total_distance_km: float = 0.0
    total_vehicles_used: int = 0
    risks: List[dict] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    @property
    def has_risks(self) -> bool:
        return len(self.risks) > 0 or len(self.unassigned_orders) > 0


@dataclass
class PlanningInput:
    warehouse: Warehouse
    delivery_points: List[DeliveryPoint]
    vehicles: List[Vehicle]
    avg_speed_kmh: float = 40.0
    depot_service_time_minutes: float = 30.0
