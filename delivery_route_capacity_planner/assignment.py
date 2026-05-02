from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

from models import (
    Warehouse, DeliveryPoint, Vehicle, Order,
    PlanningInput, PlanningResult, VehicleRoute,
    RiskType
)
from distance import DistanceCalculator, TimeUtils, RouteMetrics


@dataclass
class AssignmentCandidate:
    delivery_point: DeliveryPoint
    vehicle: Vehicle
    current_load_weight: float
    current_load_volume: Optional[float]
    can_fit: bool
    distance_from_last: float
    priority_score: float


class CapacityChecker:
    @staticmethod
    def can_fit_weight(
        vehicle: Vehicle,
        current_weight: float,
        additional_weight: float
    ) -> bool:
        return current_weight + additional_weight <= vehicle.max_weight
    
    @staticmethod
    def can_fit_volume(
        vehicle: Vehicle,
        current_volume: Optional[float],
        additional_volume: Optional[float]
    ) -> bool:
        if vehicle.max_volume is None:
            return True
        
        current = current_volume or 0.0
        additional = additional_volume or 0.0
        
        return current + additional <= vehicle.max_volume
    
    @staticmethod
    def can_fit(
        vehicle: Vehicle,
        current_weight: float,
        current_volume: Optional[float],
        delivery_point: DeliveryPoint
    ) -> Tuple[bool, float, Optional[float]]:
        new_weight = current_weight + delivery_point.total_weight
        
        if new_weight > vehicle.max_weight:
            return False, new_weight, current_volume
        
        if vehicle.max_volume is not None and delivery_point.total_volume is not None:
            current_vol = current_volume or 0.0
            new_volume = current_vol + delivery_point.total_volume
            if new_volume > vehicle.max_volume:
                return False, new_weight, new_volume
            return True, new_weight, new_volume
        
        if vehicle.max_volume is not None:
            current_vol = current_volume or 0.0
            return True, new_weight, current_vol
        
        return True, new_weight, current_volume


class VehicleAssigner:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
        self.warehouse = input_data.warehouse
        self.delivery_points = input_data.delivery_points
        self.vehicles = [v for v in input_data.vehicles if v.available]
        
        all_locations = [self.warehouse] + self.delivery_points
        self.distance_matrix = DistanceCalculator.calculate_distance_matrix(all_locations)
        self.time_matrix = DistanceCalculator.calculate_time_matrix(
            all_locations, input_data.avg_speed_kmh
        )
    
    def _sort_delivery_points(self) -> List[DeliveryPoint]:
        warehouse = self.warehouse
        
        def get_sort_key(dp: DeliveryPoint):
            distance = self.distance_matrix[(warehouse.id, dp.id)]
            
            priority = max(order.priority for order in dp.orders) if dp.orders else 1
            
            has_time_window = any(
                order.time_window is not None or dp.default_time_window is not None
                for order in dp.orders
            )
            
            time_window_urgency = 0
            if has_time_window:
                for order in dp.orders:
                    tw = order.time_window or dp.default_time_window
                    if tw:
                        window_duration = tw.duration_minutes()
                        time_window_urgency = max(time_window_urgency, 1000 / max(window_duration, 1))
            
            return (-priority, time_window_urgency, distance)
        
        return sorted(self.delivery_points, key=get_sort_key)
    
    def _find_best_vehicle(
        self,
        delivery_point: DeliveryPoint,
        active_routes: List[VehicleRoute],
        used_vehicles: Dict[str, bool]
    ) -> Tuple[Optional[VehicleRoute], bool, List[RiskType]]:
        risks: List[RiskType] = []
        candidates: List[Tuple[VehicleRoute, float, bool]] = []
        
        for route in active_routes:
            can_fit, new_weight, new_volume = CapacityChecker.can_fit(
                route.vehicle,
                route.total_weight,
                route.total_volume,
                delivery_point
            )
            
            last_location = (
                route.stops[-1].delivery_point if route.stops else self.warehouse
            )
            distance = self.distance_matrix[(last_location.id, delivery_point.id)]
            
            priority_score = (
                -distance,
                route.weight_utilization,
                len(route.stops)
            )
            
            candidates.append((route, priority_score, can_fit))
        
        available_vehicles = [
            v for v in self.vehicles if not used_vehicles.get(v.id, False)
        ]
        
        for vehicle in available_vehicles:
            can_fit, new_weight, new_volume = CapacityChecker.can_fit(
                vehicle, 0.0, None, delivery_point
            )
            
            distance = self.distance_matrix[(self.warehouse.id, delivery_point.id)]
            
            priority_score = (
                -distance - 1000,
                0.0,
                0
            )
            
            new_route = VehicleRoute(
                vehicle=vehicle,
                warehouse=self.warehouse
            )
            
            candidates.append((new_route, priority_score, can_fit))
        
        if not candidates:
            return None, False, [RiskType.INSUFFICIENT_VEHICLES]
        
        candidates.sort(key=lambda x: x[1])
        
        for route, score, can_fit in candidates:
            if can_fit:
                return route, True, []
        
        best_route = candidates[0][0]
        return best_route, False, [RiskType.OVERLOAD]
    
    def assign(self) -> PlanningResult:
        result = PlanningResult()
        
        sorted_points = self._sort_delivery_points()
        
        active_routes: List[VehicleRoute] = []
        used_vehicles: Dict[str, bool] = {}
        assigned_points: Dict[str, bool] = {}
        
        for dp in sorted_points:
            route, can_fit, risks = self._find_best_vehicle(dp, active_routes, used_vehicles)
            
            if route is None:
                result.unassigned_delivery_points.append(dp)
                result.unassigned_orders.extend(dp.orders)
                result.warnings.append(f"配送点 {dp.name} 无法分配到任何车辆")
                continue
            
            is_new_route = route not in active_routes
            
            if is_new_route:
                active_routes.append(route)
                used_vehicles[route.vehicle.id] = True
            
            if not can_fit:
                for risk in risks:
                    result.risks.append({
                        "type": risk.value,
                        "vehicle": route.vehicle.name,
                        "delivery_point": dp.name,
                        "severity": "high" if risk == RiskType.OVERLOAD else "medium"
                    })
            
            stop = self._create_stop(route, dp)
            route.stops.append(stop)
            
            route.total_weight += dp.total_weight
            if dp.total_volume is not None:
                if route.total_volume is None:
                    route.total_volume = dp.total_volume
                else:
                    route.total_volume += dp.total_volume
            
            assigned_points[dp.id] = True
        
        for dp in self.delivery_points:
            if not assigned_points.get(dp.id, False):
                result.unassigned_delivery_points.append(dp)
                result.unassigned_orders.extend(dp.orders)
        
        self._finalize_routes(active_routes)
        
        result.routes = active_routes
        result.total_vehicles_used = len(active_routes)
        result.total_distance_km = sum(r.total_distance_km for r in active_routes)
        
        for route in active_routes:
            if route.weight_utilization > 1.0:
                result.risks.append({
                    "type": RiskType.OVERLOAD.value,
                    "vehicle": route.vehicle.name,
                    "details": f"载重利用率 {route.weight_utilization*100:.1f}%",
                    "severity": "high"
                })
        
        return result
    
    def _create_stop(self, route: VehicleRoute, dp: DeliveryPoint) -> 'RouteStop':
        from models import RouteStop
        
        last_location = (
            route.stops[-1].delivery_point if route.stops else self.warehouse
        )
        
        distance = self.distance_matrix[(last_location.id, dp.id)]
        time_from_prev = self.time_matrix[(last_location.id, dp.id)]
        
        return RouteStop(
            delivery_point=dp,
            orders=dp.orders.copy(),
            distance_from_previous_km=distance,
            time_from_previous_minutes=time_from_prev
        )
    
    def _finalize_routes(self, routes: List[VehicleRoute]):
        for route in routes:
            if not route.stops:
                continue
            
            total_distance = 0.0
            
            for stop in route.stops:
                total_distance += stop.distance_from_previous_km
            
            if route.stops:
                last_stop = route.stops[-1]
                return_distance = self.distance_matrix[
                    (last_stop.delivery_point.id, self.warehouse.id)
                ]
                total_distance += return_distance
            
            route.total_distance_km = total_distance
