"""
基于规则的音乐可视化系统
根据MIDI特征，按照时间顺序一笔一笔绘制图像
"""

import json
import math
import os
import random
from pathlib import Path
from typing import Optional

import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
from matplotlib.animation import FuncAnimation
from matplotlib.collections import LineCollection, PatchCollection

from extract_features import (
    load_midi,
    extract_note_events,
    build_time_grid,
    compute_rhythm_density,
    compute_velocity_curve,
    compute_melody_contour,
    annotate_chords_from_events,
    compute_beats,
    compute_beat_chords,
    compute_measures,
    compute_measure_chords_from_beats,
    assign_chords_to_events,
    main as extract_features_main,
)


# ==================== 颜色映射规则 ====================
COLOR_MAP = {
    # 根据乐器/音色
    "Drums": (0.8, 0.2, 0.2),  # Red - powerful, warm
    "Acoustic Grand Piano": (0.9, 0.9, 0.1),  # Yellow - sharp, energetic
    "Violin": (0.9, 0.9, 0.1),  # Yellow - sharp, outward
    "Cello": (0.2, 0.4, 0.9),  # Blue - deep, inward, calm
    "Flute": (0.9, 0.9, 0.1),  # Yellow - high, bright
    "Trumpet": (0.9, 0.9, 0.1),  # Yellow - sharp, energetic
    # 默认颜色
    "default": (0.3, 0.7, 0.3),  # Green - balanced, peaceful
}

# 和弦情感映射
CHORD_EMOTION = {
    "major": (0.9, 0.9, 0.1),  # Yellow - bright, happy
    "minor": (0.2, 0.4, 0.9),  # Blue - deep, melancholic
    "diminished": (0.5, 0.2, 0.5),  # Purple - tense
    "augmented": (0.9, 0.6, 0.1),  # Orange - unstable
    "dominant 7": (0.8, 0.2, 0.2),  # Red - powerful, tension
    "major 7": (0.9, 0.9, 0.1),  # Yellow - bright
    "minor 7": (0.2, 0.4, 0.9),  # Blue - calm
    "half-diminished 7": (0.5, 0.2, 0.5),  # Purple - tense
}


def get_color_for_instrument(instrument_name: str) -> tuple:
    """根据乐器名称获取颜色"""
    return COLOR_MAP.get(instrument_name, COLOR_MAP["default"])


def get_color_for_chord(chord_name: Optional[str], base_color: tuple) -> tuple:
    """根据和弦类型调整颜色"""
    if chord_name is None:
        return base_color
    
    # 提取和弦质量
    chord_lower = chord_name.lower()
    for quality, color in CHORD_EMOTION.items():
        if quality in chord_lower:
            return color
    
    return base_color


def normalize_pitch(pitch: float, min_pitch: float = 0, max_pitch: float = 127) -> float:
    """将MIDI音高(0-127)归一化到0-1"""
    if np.isnan(pitch):
        return 0.5  # 默认中间位置
    return (pitch - min_pitch) / (max_pitch - min_pitch)


def normalize_velocity(vel: int, min_vel: int = 0, max_vel: int = 127) -> float:
    """将力度(0-127)归一化到0-1"""
    return (vel - min_vel) / (max_vel - min_vel)


def normalize_time(t: float, duration: float) -> float:
    """将时间归一化到0-1（水平位置：左到右）"""
    return t / duration if duration > 0 else 0.0


# ==================== 绘制规则实现 ====================

class MusicVisualizer:
    """音乐可视化器"""
    
    def __init__(self, width: int = 1920, height: int = 1080, dpi: int = 100, random_seed: int = 42):
        self.width = width
        self.height = height
        self.dpi = dpi
        
        # 设置随机种子，确保每次生成结果一致
        random.seed(random_seed)
        np.random.seed(random_seed)
        
        # 画布设置
        self.fig, self.ax = plt.subplots(figsize=(width/dpi, height/dpi), dpi=dpi)
        self.ax.set_xlim(0, 1)
        self.ax.set_ylim(0, 1)
        self.ax.set_aspect('equal')
        self.ax.axis('off')
        self.ax.set_facecolor('white')
        
        # 存储绘制的元素
        self.points = []
        self.lines = []
        self.shapes = []
        
        # 存储每个时间点的图形元素信息（用于导出）
        self.elements_by_time = {}  # {time: {"points": [], "lines": [], "shapes": []}}
        
        # 当前画笔位置（用于连续绘制）
        self.current_x = 0.5
        self.current_y = 0.5
        
        # 统计信息
        self.min_pitch = 127
        self.max_pitch = 0
        self.duration = 0.0
    
    def draw_point(self, x: float, y: float, event: dict, size_multiplier: float = 1.0, density: float = 0.0):
        """
        绘制点 - 按照原始规则
        
        规则：
        - Small point: light, quick, agile (like pizzicato)
        - Large point: heavy, grounded, weighty (like a timpani hit)
        - Circular point: soft, gentle, calm
        - Angular point: tense, sharp, aggressive
        - Solid point: firm, definite beat; strong attack
        - Hollow point: echo, faint beat
        """
        vel = event.get("vel", 64)
        dur = event.get("dur", 0.5)
        instrument = event.get("instrument", "")
        pitch = event.get("pitch", 64)
        t = event.get("t", 0)
        
        # 大小：Small point (轻快) vs Large point (重)
        # Small: 短音符、低力度 -> 小点
        # Large: 长音符、高力度 -> 大点
        base_size = normalize_velocity(vel) * 50 + 10
        size = base_size * (1 + dur * 0.5) * size_multiplier
        radius = size / self.width  # 归一化的半径
        
        # 形状：Circular (圆形) vs Angular (角形)
        # Circular: soft, gentle, calm -> 长音符、非鼓类
        # Angular: tense, sharp, aggressive -> 短音符、鼓类
        is_drum = instrument == "Drums"
        is_short = dur < 0.2
        
        if is_drum or is_short:
            # Angular point - 角形（三角形）
            shape_type = "triangle"
        else:
            # Circular point - 圆形
            shape_type = "circle"
        
        # 实心/空心：按照原始规则
        # Solid: firm, definite beat; strong attack -> 高力度、明确的节拍
        # Hollow: echo, faint beat -> 低力度、回声感
        is_solid = vel >= 75  # 高力度 = 实心（明确的节拍）
        if vel < 50:
            is_solid = False  # 低力度 = 空心（回声）
        
        # 颜色
        base_color = get_color_for_instrument(instrument)
        chord = event.get("chord")
        color = get_color_for_chord(chord, base_color)
        alpha = normalize_velocity(vel)
        
        # 记录图形元素信息
        if t not in self.elements_by_time:
            self.elements_by_time[t] = {"points": [], "lines": [], "shapes": []}
        
        if shape_type == "circle":
            point_info = {
                "type": "circle",
                "center_x": float(x),
                "center_y": float(y),
                "radius": float(radius),
                "color": [float(c) for c in color],
                "alpha": float(alpha),
                "filled": is_solid,
                "linewidth": 2 if not is_solid else 0,
                "pitch": int(pitch),
                "velocity": int(vel),
                "duration": float(dur),
                "instrument": instrument,
                "chord": chord
            }
            if is_solid:
                circle = plt.Circle((x, y), radius, 
                                   color=color, alpha=alpha, zorder=10)
            else:
                circle = plt.Circle((x, y), radius, 
                                   color=color, alpha=alpha*0.5, 
                                   fill=False, linewidth=2, zorder=10)
            self.ax.add_patch(circle)
            self.points.append(circle)
        else:  # triangle (angular)
            point_info = {
                "type": "triangle",
                "center_x": float(x),
                "center_y": float(y),
                "radius": float(radius),  # 外接圆半径
                "color": [float(c) for c in color],
                "alpha": float(alpha),
                "filled": is_solid,
                "linewidth": 2 if not is_solid else 0,
                "pitch": int(pitch),
                "velocity": int(vel),
                "duration": float(dur),
                "instrument": instrument,
                "chord": chord
            }
            if is_solid:
                triangle = patches.RegularPolygon((x, y), 3, 
                                                 radius=radius,
                                                 color=color, alpha=alpha, zorder=10)
            else:
                triangle = patches.RegularPolygon((x, y), 3, 
                                                 radius=radius,
                                                 color=color, alpha=alpha*0.5,
                                                 fill=False, linewidth=2, zorder=10)
            self.ax.add_patch(triangle)
            self.points.append(triangle)
        
        self.elements_by_time[t]["points"].append(point_info)
    
    def draw_line(self, x1: float, y1: float, x2: float, y2: float, 
                  event1: dict, event2: dict):
        """
        绘制线条 - 能量运动映射
        
        规则（力的方向）：
        - 水平（斜率≈0）：能量横向扩散，音高保持（停留、冥想、悬置）
        - 垂直（斜率≈∞）：能量垂直释放，音高大跳（意志、冲动）
        - 向上斜：音高上行（紧张、希望、推进、欲望）
        - 向下斜：音高下行（释放、坠落、回归、疲惫）
        - 线长 = 时间持续：duration短+attack强 -> 短线；duration长+attack平 -> 长线
        """
        vel1 = event1.get("vel", 64)
        vel2 = event2.get("vel", 64)
        dur1 = event1.get("dur", 0.5)
        dur2 = event2.get("dur", 0.5)
        avg_vel = (vel1 + vel2) / 2
        avg_dur = (dur1 + dur2) / 2
        t = event2.get("t", 0)  # 使用第二个事件的时间
        
        # 判断线条类型
        dx = x2 - x1
        dy = y2 - y1
        
        instrument = event1.get("instrument", "")
        base_color = get_color_for_instrument(instrument)
        chord = event1.get("chord")
        color = get_color_for_chord(chord, base_color)
        alpha = normalize_velocity(int(avg_vel))
        
        # 根据音高变化决定是直线还是曲线
        pitch1 = event1.get("pitch", 64)
        pitch2 = event2.get("pitch", 64)
        pitch_change = abs(pitch2 - pitch1)
        pitch_delta = pitch2 - pitch1  # 有符号的音高变化
        
        # 记录图形元素信息
        # 线的开始时间是event1的时间
        t_start = event1.get("t", 0)
        t_end = event2.get("t", 0)
        
        if t_end not in self.elements_by_time:
            self.elements_by_time[t_end] = {"points": [], "lines": [], "shapes": []}
        
        # 线的长度 = 时间持续
        # duration短+attack强 -> 短线（瞬时释放）
        # duration长+attack平 -> 长线（能量拉长）
        time_span = max(t_end - t_start, 0.0)
        # 基础线宽由力度决定
        base_linewidth = normalize_velocity(int(avg_vel)) * 3 + 1
        # 线长由时间持续决定：duration长 -> 线更粗（能量被拉长）
        linewidth = base_linewidth + avg_dur * 3.0
        
        # 计算斜率（力的方向）
        if abs(dx) < 0.01:  # 接近垂直
            slope = "vertical"
            slope_meaning = "能量垂直释放"
        elif abs(dy) < 0.01:  # 接近水平
            slope = "horizontal"
            slope_meaning = "能量横向扩散"
        elif pitch_delta > 0:  # 向上斜
            slope = "upward"
            slope_meaning = "紧张、推进、欲望"
        elif pitch_delta < 0:  # 向下斜
            slope = "downward"
            slope_meaning = "释放、回归、疲惫"
        else:
            slope = "flat"
            slope_meaning = "停留、冥想、悬置"

        # 不同斜率使用不同线型
        linestyle_map = {
            "upward": "-",      # 实线：推进
            "downward": "--",   # 虚线：释放
            "horizontal": ":",  # 点线：横向扩散
            "vertical": "-",    # 实线：垂直释放
            "flat": ":",
        }
        linestyle = linestyle_map.get(slope, "-")

        if pitch_change < 3:
            # 小变化：直线
            line_info = {
                "type": "line",
                "start_x": float(x1),
                "start_y": float(y1),
                "end_x": float(x2),
                "end_y": float(y2),
                "linewidth": float(linewidth),
                "color": [float(c) for c in color],
                "alpha": float(alpha),
                "is_curve": False,
                "pitch1": int(pitch1),
                "pitch2": int(pitch2),
                "instrument": instrument,
                "chord": chord,
                "slope": slope,
                "start_event_time": float(t_start),  # 记录起始事件时间
                "end_event_time": float(t_end)       # 记录结束事件时间
            }
            line = self.ax.plot([x1, x2], [y1, y2], 
                               color=color, linewidth=linewidth, linestyle=linestyle,
                               alpha=alpha, zorder=5)[0]
        else:
            # 大变化：曲线（使用贝塞尔曲线）
            # 简单的二次贝塞尔曲线
            mid_x = (x1 + x2) / 2
            mid_y = (y1 + y2) / 2 + (pitch2 - pitch1) * 0.1
            t_curve = np.linspace(0, 1, 50)
            curve_x = (1-t_curve)**2 * x1 + 2*(1-t_curve)*t_curve * mid_x + t_curve**2 * x2
            curve_y = (1-t_curve)**2 * y1 + 2*(1-t_curve)*t_curve * mid_y + t_curve**2 * y2
            
            line_info = {
                "type": "curve",
                "start_x": float(x1),
                "start_y": float(y1),
                "end_x": float(x2),
                "end_y": float(y2),
                "control_x": float(mid_x),  # 贝塞尔曲线控制点
                "control_y": float(mid_y),
                "curve_points": [[float(cx), float(cy)] for cx, cy in zip(curve_x, curve_y)],  # 曲线上的点
                "linewidth": float(linewidth),
                "color": [float(c) for c in color],
                "alpha": float(alpha),
                "is_curve": True,
                "pitch1": int(pitch1),
                "pitch2": int(pitch2),
                "instrument": instrument,
                "chord": chord,
                "slope": slope,
                "start_event_time": float(t_start),  # 记录起始事件时间
                "end_event_time": float(t_end)       # 记录结束事件时间
            }
            line = self.ax.plot(curve_x, curve_y, 
                               color=color, linewidth=linewidth, linestyle=linestyle,
                               alpha=alpha, zorder=5)[0]
        
        self.lines.append(line)
        self.elements_by_time[t_end]["lines"].append(line_info)
        self.current_x = x2
        self.current_y = y2
    
    def draw_shape(self, x: float, y: float, chord: Optional[str], 
                   measure_info: Optional[dict] = None):
        """
        绘制形状 - 根据和弦和音乐段落
        
        规则：
        - Circle: 和谐、完整、平静
        - Triangle: 紧张、冲突、能量
        - Square: 稳定、理性、坚固
        - Solid shape: 重的情感质量
        - Hollow shape: 透明的和谐
        """
        if chord is None:
            return
        
        # 获取时间（用于记录）
        if measure_info:
            t = measure_info.get("start", 0)
        else:
            t = 0
        
        # 根据和弦类型选择形状
        chord_lower = chord.lower()
        
        if "major" in chord_lower and "7" not in chord_lower:
            # 大调：圆形 - 和谐
            shape_type = "circle"
        elif "minor" in chord_lower:
            # 小调：三角形 - 紧张
            shape_type = "triangle"
        elif "diminished" in chord_lower or "augmented" in chord_lower:
            # 减/增和弦：方形 - 不稳定但结构稳定
            shape_type = "square"
        else:
            # 七和弦等：根据质量决定
            if "major 7" in chord_lower:
                shape_type = "circle"
            elif "minor 7" in chord_lower:
                shape_type = "triangle"
            else:
                shape_type = "square"
        
        # 大小：根据小节长度
        if measure_info:
            size = (measure_info.get("end", 0) - measure_info.get("start", 0)) * 0.1
        else:
            size = 0.05
        
        size = min(max(size, 0.02), 0.15)  # 限制大小范围
        
        # 颜色
        base_color = (0.5, 0.5, 0.5)  # 默认灰色
        color = get_color_for_chord(chord, base_color)
        
        # 实心/空心：根据和弦复杂度
        is_solid = "7" not in chord_lower  # 简单和弦用实心
        
        # 记录图形元素信息
        if t not in self.elements_by_time:
            self.elements_by_time[t] = {"points": [], "lines": [], "shapes": []}
        
        if shape_type == "circle":
            shape_info = {
                "type": "circle",
                "center_x": float(x),
                "center_y": float(y),
                "radius": float(size),
                "color": [float(c) for c in color],
                "alpha": 0.3 if is_solid else 0.1,
                "filled": is_solid,
                "linewidth": 3 if not is_solid else 0,
                "chord": chord
            }
            if is_solid:
                shape = plt.Circle((x, y), size, color=color, alpha=0.3, zorder=1)
            else:
                shape = plt.Circle((x, y), size, color=color, alpha=0.1, 
                                 fill=False, linewidth=3, zorder=1)
        elif shape_type == "triangle":
            shape_info = {
                "type": "triangle",
                "center_x": float(x),
                "center_y": float(y),
                "radius": float(size),  # 外接圆半径
                "color": [float(c) for c in color],
                "alpha": 0.3 if is_solid else 0.1,
                "filled": is_solid,
                "linewidth": 3 if not is_solid else 0,
                "chord": chord
            }
            if is_solid:
                shape = patches.RegularPolygon((x, y), 3, radius=size, 
                                             color=color, alpha=0.3, zorder=1)
            else:
                shape = patches.RegularPolygon((x, y), 3, radius=size, 
                                             color=color, alpha=0.1,
                                             fill=False, linewidth=3, zorder=1)
        else:  # square
            shape_info = {
                "type": "square",
                "center_x": float(x),
                "center_y": float(y),
                "width": float(size * 2),
                "height": float(size * 2),
                "color": [float(c) for c in color],
                "alpha": 0.3 if is_solid else 0.1,
                "filled": is_solid,
                "linewidth": 3 if not is_solid else 0,
                "chord": chord
            }
            if is_solid:
                shape = patches.Rectangle((x-size, y-size), size*2, size*2,
                                        color=color, alpha=0.3, zorder=1)
            else:
                shape = patches.Rectangle((x-size, y-size), size*2, size*2,
                                        color=color, alpha=0.1,
                                        fill=False, linewidth=3, zorder=1)
        
        self.ax.add_patch(shape)
        self.shapes.append(shape)
        self.elements_by_time[t]["shapes"].append(shape_info)
    
    def visualize_events(self, events: list, grid: np.ndarray, 
                        chord_labels: list, measures: list, 
                        rhythm_density: np.ndarray, velocity_curve: np.ndarray,
                        melody_contour: np.ndarray, tempo: float):
        """
        按时间顺序可视化所有事件
        """
        # 计算统计信息
        pitches = [e.get("pitch", 64) for e in events if e.get("pitch") is not None]
        if pitches:
            self.min_pitch = min(pitches)
            self.max_pitch = max(pitches)
        
        times = [e.get("t", 0) for e in events]
        if times:
            self.duration = max(times)
        
        # 按时间排序事件
        sorted_events = sorted(events, key=lambda e: e.get("t", 0))
        
        # 建立时间到栅格索引的映射
        grid_array = np.array(grid)
        
        # 不再绘制背景形状（移除底部形状）
        # 按时间顺序绘制每个音符（按轨道去抖，降低密度）
        prev_event_by_track = {}
        prev_x_by_track = {}
        prev_y_by_track = {}
        last_draw_time_by_track = {}
        
        for i, event in enumerate(sorted_events):
            t = event.get("t", 0)
            pitch = event.get("pitch", 64)
            
            # 计算位置 - 力场分布映射
            base_x = normalize_time(t, self.duration)  # 水平：时间（左到右）
            base_y = normalize_pitch(pitch, self.min_pitch, self.max_pitch)  # 垂直：音高（下到上）
            
            # 添加随机偏移（±5%的范围），让排布更不规则
            x_offset = random.uniform(-0.05, 0.05)
            y_offset = random.uniform(-0.05, 0.05)
            x = max(0.0, min(1.0, base_x + x_offset))  # 限制在[0,1]范围内
            y = max(0.0, min(1.0, base_y + y_offset))  # 限制在[0,1]范围内
            
            # 找到对应的栅格索引
            grid_idx = int(np.searchsorted(grid_array, t))
            if grid_idx >= len(grid_array):
                grid_idx = len(grid_array) - 1
            
            # 根据节奏密度调整点的大小，并决定是否跳过过密点
            if grid_idx < len(rhythm_density):
                density = float(rhythm_density[grid_idx])
                base_size_multiplier = 1.0 + density * 0.05
            else:
                density = 0.0
                base_size_multiplier = 1.0

            # 力场分布：根据位置调整大小（能量放大）
            # 中心(0.5, 0.5) = 最小力场
            # 边缘和角落 = 力被放大
            center_x, center_y = 0.5, 0.5
            dist_to_center = math.sqrt((x - center_x)**2 + (y - center_y)**2)
            # 到角落的最大距离（从中心到角落）
            max_dist = math.sqrt(0.5**2 + 0.5**2)
            # 力场系数：中心=1.0，边缘=1.2，角落=1.5
            force_field_multiplier = 1.0 + (dist_to_center / max_dist) * 0.5
            # 合并所有倍数
            size_multiplier = base_size_multiplier * force_field_multiplier

            # 适度减少事件数量：稍微更严格的过滤
            last_time = last_draw_time_by_track.get(event.get("track"), -1e9)
            # 稍微增加最小时间间隔（更稀疏）
            min_gap = 1.2 + 0.3 * density  # 至少1.2秒间隔，密度大时更长（从1.0增加到1.2）
            if t - last_time < min_gap:
                continue

            # 稍微更严格的过滤：只保留最重要的音符
            vel = event.get("vel", 64)
            # 只保留力度较高的音符（力度<80的85%概率跳过，从80%增加到85%）
            if vel < 80 and random.random() < 0.85:
                continue
            # 力度<90的也有55%概率跳过（从50%增加到55%）
            elif vel < 90 and random.random() < 0.55:
                continue
            # 高密度时稍微减少更多
            if density > 1.0 and random.random() < 0.85:  # 从80%增加到85%
                continue
            elif density > 0.5 and random.random() < 0.65:  # 从60%增加到65%
                continue
            # 全局稀疏化：所有音符都有35%概率被跳过（从30%增加到35%）
            if random.random() < 0.35:
                continue
            
            # 绘制点
            self.draw_point(x, y, event, size_multiplier, density=density)
            
            # 如果前一个事件存在，绘制连线
            prev_event = prev_event_by_track.get(event.get("track"))
            prev_x = prev_x_by_track.get(event.get("track"))
            prev_y = prev_y_by_track.get(event.get("track"))

            if prev_event is not None and prev_x is not None and prev_y is not None:
                # 只连接同一轨道的音符，或者时间接近的音符
                time_gap = t - prev_event.get("t", 0)
                same_track = event.get("track") == prev_event.get("track")
                
                # 减少连线：只连接时间间隔较大、音高变化明显的音符（更稀疏）
                if same_track and time_gap < 3.0 and time_gap > 0.3:  # 0.3-3秒内的同一轨道音符
                    # 只连接音高变化明显的音符（增加视觉多样性）
                    pitch_change = abs(event.get("pitch", 64) - prev_event.get("pitch", 64))
                    if pitch_change > 2:  # 至少2个半音的变化才连线
                        self.draw_line(prev_x, prev_y, x, y, prev_event, event)
            
            prev_event_by_track[event.get("track")] = event
            prev_x_by_track[event.get("track")] = x
            prev_y_by_track[event.get("track")] = y
            last_draw_time_by_track[event.get("track")] = t
    
    def save(self, filename: str):
        """保存图像"""
        self.fig.savefig(filename, dpi=self.dpi, bbox_inches='tight', 
                        facecolor='white', edgecolor='none')
        print(f"Saved visualization to {filename}")
    
    def show(self):
        """显示图像"""
        plt.show()
    
    def save_elements_json(self, filename: str, draw_duration: float = 0.3):
        """
        保存每个动作的图形元素信息到JSON文件
        
        格式：
        {
            "metadata": {
                "width": 1920,
                "height": 1080,
                "duration": 10.5,
                "min_pitch": 48,
                "max_pitch": 84
            },
            "actions": [
                {
                    "action_type": "draw_point",
                    "start_time": 0.0,
                    "end_time": 0.1,
                    "element": {
                        "type": "circle",
                        "center_x": 0.1,
                        "center_y": 0.5,
                        ...
                    }
                },
                ...
            ]
        }
        
        Args:
            filename: 输出文件名
            draw_duration: 每个绘制动作的持续时间（秒），默认0.3秒（确保每个时间段只有一个过程）
        """
        # 收集所有动作，带时间信息
        raw_actions = []
        
        # 按时间排序
        sorted_times = sorted(self.elements_by_time.keys())
        
        # 处理形状 - 按小节开始时间顺序
        # 形状应该在小节开始时绘制，而不是在时间0全部绘制
        for t in sorted_times:
            for shape in self.elements_by_time[t]["shapes"]:
                # 形状在小节开始时绘制
                measure_start = t
                # 形状持续时间较短，只用于标记小节开始
                shape_duration = draw_duration * 2  # 形状绘制时间稍长一些
                
                raw_actions.append({
                    "action_type": "draw_shape",
                    "event_time": float(measure_start),  # 小节开始时间
                    "element": shape,
                    "preferred_duration": float(shape_duration)
                })
        
        # 处理点和线 - 按时间顺序，同一时间点的元素也要串行化
        for t in sorted_times:
            time_elements = self.elements_by_time[t]
            
            # 处理点 - 同一时间点的多个点也要分开
            for point in time_elements["points"]:
                note_duration = point.get("duration", draw_duration)
                # 每个动作给的时间更长，确保"一个时间段一个过程"
                raw_actions.append({
                    "action_type": "draw_point",
                    "event_time": float(t),  # 音符开始时间
                    "element": point,
                    "preferred_duration": float(max(note_duration, draw_duration * 1.5))  # 至少1.5倍draw_duration
                })
            
            # 处理线
            for line in time_elements["lines"]:
                # 使用line中记录的起始和结束事件时间
                start_event_time = line.get("start_event_time", t)
                end_event_time = line.get("end_event_time", t)
                line_duration = max(end_event_time - start_event_time, draw_duration)
                
                raw_actions.append({
                    "action_type": "draw_line",
                    "event_time": float(start_event_time),  # 线的开始时间（第一个音符）
                    "element": line,
                    "preferred_duration": float(max(line_duration, draw_duration * 2.0))  # 至少2倍draw_duration
                })
        
        # 按事件时间排序，同一时间的按类型排序（shape -> point -> line）
        type_priority = {"draw_shape": 0, "draw_point": 1, "draw_line": 2}
        raw_actions.sort(key=lambda a: (a["event_time"], type_priority.get(a["action_type"], 99)))
        
        # 确保动作不重叠（严格串行化）
        adjusted_actions = []
        current_end = 0.0
        
        for raw_action in raw_actions:
            event_time = raw_action["event_time"]
            preferred_duration = raw_action["preferred_duration"]
            
            # 无论事件时间是什么，都从前一个动作的结束时间开始
            # 这样确保严格串行化，同一时间点的多个元素也会被分开
            start_time = current_end
            
            # 确保最小持续时间（每个动作至少持续draw_duration）
            duration = max(preferred_duration, draw_duration)
            end_time = start_time + duration
            
            adjusted_actions.append({
                "action_type": raw_action["action_type"],
                "start_time": float(start_time),
                "end_time": float(end_time),
                "element": raw_action["element"]
            })
            
            current_end = end_time
        
        output_data = {
            "metadata": {
                "width": self.width,
                "height": self.height,
                "duration": float(self.duration),
                "min_pitch": int(self.min_pitch),
                "max_pitch": int(self.max_pitch)
            },
            "actions": adjusted_actions
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        print(f"Saved elements data to {filename}")
        print(f"Total actions: {len(adjusted_actions)}")
        if adjusted_actions:
            print(f"Actions time range: {adjusted_actions[0]['start_time']:.2f}s - {adjusted_actions[-1]['end_time']:.2f}s")


class AnimatedMusicVisualizer(MusicVisualizer):
    """支持动画的音乐可视化器 - 展示逐笔绘制过程"""
    
    def __init__(self, width: int = 1920, height: int = 1080, dpi: int = 100, random_seed: int = 42):
        super().__init__(width, height, dpi, random_seed)
        self.animation_events = []
        self.animation_shapes = []
        self.current_frame = 0
    
    def prepare_animation(self, events: list, grid: np.ndarray, 
                         chord_labels: list, measures: list,
                         rhythm_density: np.ndarray, velocity_curve: np.ndarray,
                         melody_contour: np.ndarray, tempo: float):
        """准备动画数据"""
        # 计算统计信息
        pitches = [e.get("pitch", 64) for e in events if e.get("pitch") is not None]
        if pitches:
            self.min_pitch = min(pitches)
            self.max_pitch = max(pitches)
        
        times = [e.get("t", 0) for e in events]
        if times:
            self.duration = max(times)
        
        # 按时间排序事件
        sorted_events = sorted(events, key=lambda e: e.get("t", 0))
        
        # 建立时间到栅格索引的映射
        grid_array = np.array(grid)
        
        # 准备小节背景形状（在动画开始时绘制）
        for measure in measures:
            start_t = measure.get("start", 0)
            end_t = measure.get("end", self.duration)
            x = normalize_time((start_t + end_t) / 2, self.duration)
            y = 0.5
            
            measure_start_idx = int(np.searchsorted(grid_array, start_t))
            measure_end_idx = int(np.searchsorted(grid_array, end_t))
            if measure_end_idx > measure_start_idx:
                measure_chords = [chord_labels[i] for i in range(measure_start_idx, 
                                                               min(measure_end_idx, len(chord_labels)))]
                measure_chords = [c for c in measure_chords if c is not None]
                if measure_chords:
                    from collections import Counter
                    main_chord = Counter(measure_chords).most_common(1)[0][0]
                    self.animation_shapes.append({
                        "x": x, "y": y, "chord": main_chord, "measure": measure
                    })
        
        # 准备事件绘制顺序
        prev_event = None
        prev_x = None
        prev_y = None
        
        for i, event in enumerate(sorted_events):
            t = event.get("t", 0)
            pitch = event.get("pitch", 64)
            
            x = normalize_time(t, self.duration)
            y = normalize_pitch(pitch, self.min_pitch, self.max_pitch)
            
            grid_idx = int(np.searchsorted(grid_array, t))
            if grid_idx >= len(grid_array):
                grid_idx = len(grid_array) - 1
            
            if grid_idx < len(rhythm_density):
                density = float(rhythm_density[grid_idx])
                size_multiplier = 1.0 + density * 0.1
            else:
                density = 0.0
                size_multiplier = 1.0
            
            # 存储绘制信息
            draw_info = {
                "event": event,
                "x": x,
                "y": y,
                "size_multiplier": size_multiplier,
                "density": density,
                "prev_event": prev_event,
                "prev_x": prev_x,
                "prev_y": prev_y,
            }
            self.animation_events.append(draw_info)
            
            prev_event = event
            prev_x = x
            prev_y = y
    
    def animate_frame(self, frame: int):
        """绘制第frame帧"""
        # 清除当前帧（保留背景形状）
        # 只清除点和线，保留形状
        for patch in self.points:
            if patch in self.ax.patches:
                patch.remove()
        for line in self.lines:
            if line in self.ax.lines:
                line.remove()
        self.points.clear()
        self.lines.clear()
        
        # 绘制到当前帧的所有事件
        for i in range(min(frame + 1, len(self.animation_events))):
            draw_info = self.animation_events[i]
            event = draw_info["event"]
            x = draw_info["x"]
            y = draw_info["y"]
            size_multiplier = draw_info["size_multiplier"]
            
            # 绘制点
            density = draw_info.get("density", 0.0)
            self.draw_point(x, y, event, size_multiplier, density=density)
            
            # 绘制连线
            if draw_info["prev_event"] is not None:
                prev_x = draw_info["prev_x"]
                prev_y = draw_info["prev_y"]
                time_gap = event.get("t", 0) - draw_info["prev_event"].get("t", 0)
                same_track = event.get("track") == draw_info["prev_event"].get("track")
                
                if same_track and time_gap < 2.0:
                    self.draw_line(prev_x, prev_y, x, y, draw_info["prev_event"], event)
        
        return self.points + self.lines
    
    def create_animation(self, interval: int = 50, save_path: Optional[str] = None):
        """创建动画
        
        Args:
            interval: 每帧间隔（毫秒）
            save_path: 保存动画的路径（可选，支持.gif或.mp4）
        """
        # 先绘制背景形状
        for shape_info in self.animation_shapes:
            self.draw_shape(shape_info["x"], shape_info["y"], 
                          shape_info["chord"], shape_info["measure"])
        
        # 创建动画
        frames = len(self.animation_events)
        anim = FuncAnimation(self.fig, self.animate_frame, frames=frames,
                           interval=interval, blit=False, repeat=True)
        
        if save_path:
            print(f"Saving animation to {save_path}...")
            if save_path.endswith('.gif'):
                anim.save(save_path, writer='pillow', fps=1000//interval)
            elif save_path.endswith('.mp4'):
                try:
                    anim.save(save_path, writer='ffmpeg', fps=1000//interval)
                except Exception as e:
                    print(f"Error saving MP4: {e}")
                    print("Trying GIF instead...")
                    gif_path = save_path.replace('.mp4', '.gif')
                    anim.save(gif_path, writer='pillow', fps=1000//interval)
                    print(f"Saved as GIF: {gif_path}")
            else:
                print(f"Unsupported format, saving as GIF...")
                gif_path = save_path + '.gif'
                anim.save(gif_path, writer='pillow', fps=1000//interval)
            print(f"Animation saved!")
        else:
            plt.show()
        
        return anim


def visualize_from_midi(midi_path: str, output_path: Optional[str] = None,
                        width: int = 1920, height: int = 1080,
                        animated: bool = False, animation_interval: int = 50,
                        elements_json_path: Optional[str] = None,
                        auto_extract: bool = True, random_seed: int = 42):
    """
    从MIDI文件直接生成可视化
    
    Args:
        midi_path: MIDI文件路径
        output_path: 输出图像路径（可选）
        width: 图像宽度（像素）
        height: 图像高度（像素）
        animated: 是否创建动画
        animation_interval: 动画每帧间隔（毫秒）
        elements_json_path: 保存图形元素信息的JSON文件路径（可选）
        auto_extract: 是否自动重新提取特征（默认True）
    """
    # 自动重新提取特征
    if auto_extract:
        print(f"Auto-extracting features from {midi_path}...")
        import os
        # 获取MIDI文件名（不含扩展名）作为输出前缀
        midi_basename = os.path.splitext(os.path.basename(midi_path))[0]
        try:
            extract_features_main(midi_path, midi_basename)
            print(f"Features extracted and saved with prefix: {midi_basename}")
        except Exception as e:
            print(f"Warning: Auto-extraction failed: {e}")
            print("Continuing with manual feature extraction...")
    
    # 提取特征
    print(f"Loading MIDI: {midi_path}")
    pm = load_midi(midi_path)
    events = extract_note_events(pm)
    grid, tempo = build_time_grid(pm, subdivision=4)
    
    print(f"Extracting features...")
    rhythm_density = compute_rhythm_density(events, grid, window_size=1)
    velocity_curve = compute_velocity_curve(events, grid, window_size=4)
    melody_contour = compute_melody_contour(events, grid)
    chord_labels = annotate_chords_from_events(events, grid)
    
    beats = compute_beats(pm)
    beat_chords = compute_beat_chords(grid, chord_labels, beats)
    measures = compute_measures(pm)
    measure_chords = compute_measure_chords_from_beats(beat_chords, measures)
    
    assign_chords_to_events(events, grid, chord_labels)
    
    # 创建可视化器
    if animated:
        print(f"Creating animated visualization...")
        visualizer = AnimatedMusicVisualizer(width=width, height=height, random_seed=random_seed)
        visualizer.prepare_animation(
            events, grid, chord_labels, measures,
            rhythm_density, velocity_curve, melody_contour, tempo
        )
        visualizer.create_animation(interval=animation_interval, save_path=output_path)
    else:
        print(f"Creating visualization...")
        visualizer = MusicVisualizer(width=width, height=height, random_seed=random_seed)
        visualizer.visualize_events(
            events, grid, chord_labels, measures,
            rhythm_density, velocity_curve, melody_contour, tempo
        )
        
        # 保存或显示
        if output_path:
            visualizer.save(output_path)
        else:
            visualizer.show()
    
    # 保存图形元素信息到JSON
    if elements_json_path:
        visualizer.save_elements_json(elements_json_path)
    elif output_path:
        # 如果没有指定elements_json_path，自动生成一个
        base_name = os.path.splitext(output_path)[0]
        elements_json_path = f"{base_name}_elements.json"
        visualizer.save_elements_json(elements_json_path)
    
    return visualizer


def visualize_from_json(events_json_path: str, time_series_csv_path: str,
                       beat_chords_json_path: str, measure_chords_json_path: str,
                       output_path: Optional[str] = None,
                       width: int = 1920, height: int = 1080, random_seed: int = 42):
    """
    从已提取的特征JSON/CSV文件生成可视化
    
    Args:
        events_json_path: 事件JSON文件路径
        time_series_csv_path: 时间序列CSV文件路径
        beat_chords_json_path: 拍子级和弦JSON文件路径
        measure_chords_json_path: 小节级和弦JSON文件路径
        output_path: 输出图像路径（可选）
        width: 图像宽度（像素）
        height: 图像高度（像素）
    """
    import pandas as pd
    
    # 加载数据
    print(f"Loading features from files...")
    with open(events_json_path, 'r', encoding='utf-8') as f:
        events = json.load(f)
    
    df = pd.read_csv(time_series_csv_path)
    grid = df['t'].values
    rhythm_density = df['rhythm_density'].values
    velocity_curve = df['velocity'].values
    melody_contour = df['melody_pitch'].values
    chord_labels = df['chord'].tolist()
    
    with open(measure_chords_json_path, 'r', encoding='utf-8') as f:
        measures = json.load(f)
    
    # 获取tempo（从第一个事件）
    tempo = events[0].get("tempo", 120.0) if events else 120.0
    
    # 创建可视化器
    print(f"Creating visualization...")
    visualizer = MusicVisualizer(width=width, height=height, random_seed=random_seed)
    visualizer.visualize_events(
        events, grid, chord_labels, measures,
        rhythm_density, velocity_curve, melody_contour, tempo
    )
    
    # 保存或显示
    if output_path:
        visualizer.save(output_path)
    else:
        visualizer.show()
    
    return visualizer


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Music visualization based on rules")
    parser.add_argument("--midi", type=str, help="MIDI file path")
    parser.add_argument("--events_json", type=str, help="Events JSON file path")
    parser.add_argument("--time_series_csv", type=str, help="Time series CSV file path")
    parser.add_argument("--beat_chords_json", type=str, help="Beat chords JSON file path")
    parser.add_argument("--measure_chords_json", type=str, help="Measure chords JSON file path")
    parser.add_argument("--output", type=str, default="music_visualization.png", 
                       help="Output image/animation path")
    parser.add_argument("--width", type=int, default=1920, help="Image width in pixels")
    parser.add_argument("--height", type=int, default=1080, help="Image height in pixels")
    parser.add_argument("--animated", action="store_true", 
                       help="Create animated visualization (output should be .gif or .mp4)")
    parser.add_argument("--animation_interval", type=int, default=50,
                       help="Animation frame interval in milliseconds")
    parser.add_argument("--elements_json", type=str, 
                       help="Path to save elements JSON file (auto-generated if not specified)")
    parser.add_argument("--no_auto_extract", action="store_true",
                       help="Disable automatic feature extraction")
    parser.add_argument("--random_seed", type=int, default=42,
                       help="Random seed for reproducible results (default: 42)")
    
    args = parser.parse_args()
    
    if args.midi:
        visualize_from_midi(args.midi, args.output, args.width, args.height,
                          animated=args.animated, animation_interval=args.animation_interval,
                          elements_json_path=args.elements_json,
                          auto_extract=not args.no_auto_extract, random_seed=args.random_seed)
    elif args.events_json and args.time_series_csv and args.measure_chords_json:
        visualize_from_json(
            args.events_json, args.time_series_csv,
            args.beat_chords_json or "", args.measure_chords_json,
            args.output, args.width, args.height, random_seed=args.random_seed
        )
    else:
        print("Please provide either --midi or all JSON/CSV files")
        parser.print_help()

