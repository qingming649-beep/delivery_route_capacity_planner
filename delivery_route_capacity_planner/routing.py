from typing import List, Dict, Tuple, Optional
from datetime import time

from models import (
    Warehouse, DeliveryPoint, Vehicle, Order,
    PlanningInput, PlanningResult, VehicleRoute, RouteStop,
    TimeWindow, RiskType
)
from distance import DistanceCalculator, TimeUtils, RouteMetrics


class RouteOptimizer:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
        self.warehouse = input_data.warehouse
        
        all_locations = [self.warehouse] + input_data.delivery_points
        self.distance_matrix = DistanceCalculator.calculate_distance_matrix(all_locations)
        self.time_matrix = DistanceCalculator.calculate_time_matrix(
            all_locations, input_data.avg_speed_kmh
        )
    
    def optimize_route_order(self, route: VehicleRoute) -> VehicleRoute:
        if not route.stops or len(route.stops) <= 1:
            return route
        
        stops = route.stops
        delivery_points = [stop.delivery_point for stop in stops]
        
        ordered_points = RouteMetrics.nearest_neighbor_heuristic(
            self.warehouse,
            delivery_points,
            self.distance_matrix
        )
        
        point_to_stop = {stop.delivery_point.id: stop for stop in stops}
        
        ordered_stops = []
        for i, point in enumerate(ordered_points):
            stop = point_to_stop[point.id]
            
            prev_location = (
                self.warehouse if i == 0 
                else ordered_points[i - 1]
            )
            
            stop.distance_from_previous_km = self.distance_matrix[
                (prev_location.id, point.id)
            ]
            stop.time_from_previous_minutes = self.time_matrix[
                (prev_location.id, point.id)
            ]
            
            ordered_stops.append(stop)
        
        route.stops = ordered_stops
        
        return route
    
    def optimize_all_routes(self, result: PlanningResult) -> PlanningResult:
        for route in result.routes:
            self.optimize_route_order(route)
        
        self._recalculate_route_distances(result)
        
        return result
    
    def _recalculate_route_distances(self, result: PlanningResult):
        for route in result.routes:
            if not route.stops:
                continue
            
            total_distance = 0.0
            for stop in route.stops:
                total_distance += stop.distance_from_previous_km
            
            last_stop = route.stops[-1]
            return_distance = self.distance_matrix[
                (last_stop.delivery_point.id, self.warehouse.id)
            ]
            total_distance += return_distance
            
            route.total_distance_km = total_distance
        
        result.total_distance_km = sum(
            route.total_distance_km for route in result.routes
        )


class TimeWindowValidator:
    def __init__(self, input_data: PlanningInput):
        self.input = input_data
        self.warehouse = input_data.warehouse
        
        all_locations = [self.warehouse] + input_data.delivery_points
        self.distance_matrix = DistanceCalculator.calculate_distance_matrix(all_locations)
        self.time_matrix = DistanceCalculator.calculate_time_matrix(
            all_locations, input_data.avg_speed_kmh
        )
    
    def _get_effective_time_window(self, stop: RouteStop) -> Optional[TimeWindow]:
        for order in stop.orders:
            if order.time_window:
                return order.time_window
        
        dp = stop.delivery_point
        if dp.default_time_window:
            return dp.default_time_window
        
        return None
    
    def calculate_schedule(self, route: VehicleRoute) -> Dict[str, time]:
        schedule = {}
        
        current_time = self.warehouse.earliest_departure
        route.departure_time = current_time
        
        schedule["warehouse_departure"] = current_time
        
        for i, stop in enumerate(route.stops):
            travel_time = stop.time_from_previous_minutes
            arrival_time = TimeUtils.add_minutes(current_time, travel_time)
            
            stop.arrival_time = arrival_time
            
            time_window = self._get_effective_time_window(stop)
            
            if time_window:
                wait_minutes = TimeUtils.get_wait_minutes(arrival_time, time_window.start)
                if wait_minutes > 0:
                    arrival_time = TimeUtils.add_minutes(arrival_time, wait_minutes)
                
                service_start = arrival_time
                late_minutes = TimeUtils.get_late_minutes(service_start, time_window.end)
                if late_minutes > 0:
                    if RiskType.TIME_WINDOW_VIOLATION not in stop.risks:
                        stop.risks.append(RiskType.TIME_WINDOW_VIOLATION)
            
            departure_time = TimeUtils.add_minutes(
                arrival_time,
                stop.delivery_point.total_service_time
            )
            stop.departure_time = departure_time
            
            schedule[f"stop_{i}_arrival"] = arrival_time
            schedule[f"stop_{i}_departure"] = departure_time
            
            current_time = departure_time
        
        if route.stops:
            last_stop = route.stops[-1]
            return_time_minutes = self.time_matrix[
                (last_stop.delivery_point.id, self.warehouse.id)
            ]
            return_time = TimeUtils.add_minutes(current_time, return_time_minutes)
            route.return_time = return_time
            schedule["warehouse_return"] = return_time
        
        route.total_time_minutes = TimeUtils.time_difference_minutes(
            route.return_time or current_time,
            route.departure_time
        )
        
        return schedule
    
    def validate_route(self, route: VehicleRoute) -> List[Dict]:
        violations = []
        
        if not route.stops:
            return violations
        
        self.calculate_schedule(route)
        
        for i, stop in enumerate(route.stops):
            time_window = self._get_effective_time_window(stop)
            
            if time_window and stop.arrival_time:
                late_minutes = TimeUtils.get_late_minutes(stop.arrival_time, time_window.end)
                
                if late_minutes > 0:
                    violations.append({
                        "type": RiskType.TIME_WINDOW_VIOLATION.value,
                        "vehicle": route.vehicle.name,
                        "delivery_point": stop.delivery_point.name,
                        "stop_index": i + 1,
                        "arrival_time": stop.arrival_time.strftime("%H:%M"),
                        "time_window": str(time_window),
                        "late_minutes": round(late_minutes, 1),
                        "severity": "high" if late_minutes > 30 else "medium"
                    })
        
        if route.return_time:
            if TimeUtils.is_time_after(route.return_time, self.warehouse.latest_return):
                late_return = TimeUtils.time_difference_minutes(
                    route.return_time,
                    self.warehouse.latest_return
                )
                violations.append({
                    "type": "晚归超时",
                    "vehicle": route.vehicle.name,
                    "return_time": route.return_time.strftime("%H:%M"),
                    "latest_return": self.warehouse.latest_return.strftime("%H:%M"),
                    "late_minutes": round(late_return, 1),
                    "severity": "medium"
                })
        
        return violations
    
    def validate_all_routes(self, result: PlanningResult) -> PlanningResult:
        for route in result.routes:
            violations = self.validate_route(route)
            result.risks.extend(violations)
        
        return result
