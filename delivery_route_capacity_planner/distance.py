import math
from typing import Dict, Tuple, List, Optional
from datetime import time, datetime, timedelta

from models import Location


class DistanceCalculator:
    EARTH_RADIUS_KM = 6371.0
    
    @staticmethod
    def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)
        
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return DistanceCalculator.EARTH_RADIUS_KM * c
    
    @staticmethod
    def distance_between(loc1: Location, loc2: Location) -> float:
        return DistanceCalculator.haversine_distance(
            loc1.latitude, loc1.longitude,
            loc2.latitude, loc2.longitude
        )
    
    @staticmethod
    def calculate_distance_matrix(
        locations: List[Location]
    ) -> Dict[Tuple[str, str], float]:
        matrix = {}
        for i, loc1 in enumerate(locations):
            for j, loc2 in enumerate(locations):
                if i == j:
                    matrix[(loc1.id, loc2.id)] = 0.0
                else:
                    matrix[(loc1.id, loc2.id)] = DistanceCalculator.distance_between(loc1, loc2)
        return matrix
    
    @staticmethod
    def calculate_time_matrix(
        locations: List[Location],
        avg_speed_kmh: float
    ) -> Dict[Tuple[str, str], float]:
        distance_matrix = DistanceCalculator.calculate_distance_matrix(locations)
        time_matrix = {}
        
        for (from_id, to_id), distance in distance_matrix.items():
            if distance == 0:
                time_matrix[(from_id, to_id)] = 0.0
            else:
                time_matrix[(from_id, to_id)] = (distance / avg_speed_kmh) * 60
        
        return time_matrix


class TimeUtils:
    @staticmethod
    def time_to_minutes(t: time) -> float:
        return t.hour * 60 + t.minute + t.second / 60
    
    @staticmethod
    def minutes_to_time(minutes: float) -> time:
        total_minutes = int(minutes)
        hours = total_minutes // 60
        mins = total_minutes % 60
        secs = int((minutes - total_minutes) * 60)
        
        hours = hours % 24
        
        return time(hour=hours, minute=mins, second=secs)
    
    @staticmethod
    def add_minutes(t: time, minutes: float) -> time:
        total_minutes = TimeUtils.time_to_minutes(t) + minutes
        return TimeUtils.minutes_to_time(total_minutes)
    
    @staticmethod
    def time_difference_minutes(t1: time, t2: time) -> float:
        mins1 = TimeUtils.time_to_minutes(t1)
        mins2 = TimeUtils.time_to_minutes(t2)
        return mins1 - mins2
    
    @staticmethod
    def is_time_before(t1: time, t2: time) -> bool:
        return TimeUtils.time_to_minutes(t1) < TimeUtils.time_to_minutes(t2)
    
    @staticmethod
    def is_time_after(t1: time, t2: time) -> bool:
        return TimeUtils.time_to_minutes(t1) > TimeUtils.time_to_minutes(t2)
    
    @staticmethod
    def time_in_window(t: time, window_start: time, window_end: time) -> bool:
        t_mins = TimeUtils.time_to_minutes(t)
        start_mins = TimeUtils.time_to_minutes(window_start)
        end_mins = TimeUtils.time_to_minutes(window_end)
        return start_mins <= t_mins <= end_mins
    
    @staticmethod
    def get_late_minutes(t: time, window_end: time) -> float:
        t_mins = TimeUtils.time_to_minutes(t)
        end_mins = TimeUtils.time_to_minutes(window_end)
        return max(0.0, t_mins - end_mins)
    
    @staticmethod
    def get_wait_minutes(t: time, window_start: time) -> float:
        t_mins = TimeUtils.time_to_minutes(t)
        start_mins = TimeUtils.time_to_minutes(window_start)
        return max(0.0, start_mins - t_mins)


class RouteMetrics:
    @staticmethod
    def calculate_route_distance(
        locations: List[Location],
        distance_matrix: Dict[Tuple[str, str], float]
    ) -> float:
        if len(locations) < 2:
            return 0.0
        
        total = 0.0
        for i in range(len(locations) - 1):
            total += distance_matrix[(locations[i].id, locations[i + 1].id)]
        
        return total
    
    @staticmethod
    def nearest_neighbor_heuristic(
        start: Location,
        locations: List[Location],
        distance_matrix: Dict[Tuple[str, str], float]
    ) -> List[Location]:
        if not locations:
            return []
        
        unvisited = locations.copy()
        visited = [start]
        current = start
        
        while unvisited:
            nearest = min(
                unvisited,
                key=lambda loc: distance_matrix[(current.id, loc.id)]
            )
            visited.append(nearest)
            unvisited.remove(nearest)
            current = nearest
        
        return visited[1:]
    
    @staticmethod
    def farthest_neighbor_heuristic(
        start: Location,
        locations: List[Location],
        distance_matrix: Dict[Tuple[str, str], float]
    ) -> List[Location]:
        if not locations:
            return []
        
        unvisited = locations.copy()
        visited = [start]
        current = start
        
        while unvisited:
            farthest = max(
                unvisited,
                key=lambda loc: distance_matrix[(current.id, loc.id)]
            )
            visited.append(farthest)
            unvisited.remove(farthest)
            current = farthest
        
        return visited[1:]
    
    @staticmethod
    def cluster_by_distance(
        locations: List[Location],
        num_clusters: int,
        distance_matrix: Dict[Tuple[str, str], float]
    ) -> List[List[Location]]:
        if num_clusters <= 0 or not locations:
            return []
        
        if num_clusters >= len(locations):
            return [[loc] for loc in locations]
        
        centroids = []
        remaining = locations.copy()
        
        first_centroid = max(
            remaining,
            key=lambda loc: sum(distance_matrix[(loc.id, other.id)] for other in remaining)
        )
        centroids.append(first_centroid)
        remaining.remove(first_centroid)
        
        for _ in range(num_clusters - 1):
            if not remaining:
                break
            
            next_centroid = max(
                remaining,
                key=lambda loc: min(
                    distance_matrix[(loc.id, centroid.id)] for centroid in centroids
                )
            )
            centroids.append(next_centroid)
            remaining.remove(next_centroid)
        
        clusters: List[List[Location]] = [[] for _ in range(len(centroids))]
        
        for loc in locations:
            nearest_idx = min(
                range(len(centroids)),
                key=lambda idx: distance_matrix[(loc.id, centroids[idx].id)]
            )
            clusters[nearest_idx].append(loc)
        
        return clusters
