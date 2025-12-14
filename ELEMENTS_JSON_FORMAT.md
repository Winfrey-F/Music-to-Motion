# 图形元素JSON文件格式说明

## 概述

`visualize_music.py` 会生成一个JSON文件，记录每个时间点的所有图形元素的坐标和形状信息。这个文件可以用于：
- 在其他系统中重现可视化
- 分析音乐与视觉的对应关系
- 导出到其他格式（SVG、PDF等）

## 文件结构

```json
{
  "metadata": {
    "width": 1920,        // 画布宽度（像素）
    "height": 1080,       // 画布高度（像素）
    "duration": 7.2,      // 音乐总时长（秒）
    "min_pitch": 41,      // 最低音高（MIDI编号）
    "max_pitch": 74       // 最高音高（MIDI编号）
  },
  "elements": [
    {
      "time": 0.0,        // 时间点（秒）
      "points": [...],    // 在该时间点绘制的点
      "lines": [...],     // 在该时间点绘制的线条
      "shapes": [...]     // 在该时间点绘制的形状
    },
    ...
  ]
}
```

## 坐标系统

所有坐标都是归一化的，范围在 [0, 1]：
- **X轴（水平）**: 0 = 最左边，1 = 最右边（对应时间）
- **Y轴（垂直）**: 0 = 最下面，1 = 最上面（对应音高）

要转换为像素坐标：
- `pixel_x = normalized_x * width`
- `pixel_y = normalized_y * height`

## 点（Points）

### 圆形点（Circle）

```json
{
  "type": "circle",
  "center_x": 0.1,              // 圆心X坐标（归一化）
  "center_y": 0.5,              // 圆心Y坐标（归一化）
  "radius": 0.02,               // 半径（归一化）
  "color": [0.9, 0.9, 0.1],     // RGB颜色（0-1范围）
  "alpha": 0.8,                 // 透明度（0-1）
  "filled": true,               // 是否填充
  "linewidth": 0,               // 边框宽度（如果filled=false，则>0）
  "pitch": 64,                  // MIDI音高
  "velocity": 76,               // 力度（0-127）
  "duration": 2.4,              // 音符时长（秒）
  "instrument": "Acoustic Grand Piano",
  "chord": "C major"
}
```

### 三角形点（Triangle）

```json
{
  "type": "triangle",
  "center_x": 0.1,              // 中心X坐标（归一化）
  "center_y": 0.5,              // 中心Y坐标（归一化）
  "radius": 0.02,               // 外接圆半径（归一化）
  "color": [0.9, 0.9, 0.1],
  "alpha": 0.8,
  "filled": true,
  "linewidth": 0,
  "pitch": 64,
  "velocity": 76,
  "duration": 0.15,
  "instrument": "Drums",
  "chord": null
}
```

## 线条（Lines）

### 直线（Line）

```json
{
  "type": "line",
  "start_x": 0.0,               // 起点X坐标
  "start_y": 0.5,               // 起点Y坐标
  "end_x": 0.1,                 // 终点X坐标
  "end_y": 0.6,                 // 终点Y坐标
  "linewidth": 3.0,              // 线条粗细
  "color": [0.9, 0.9, 0.1],
  "alpha": 0.8,
  "is_curve": false,             // 是否为曲线
  "pitch1": 64,                  // 起始音高
  "pitch2": 72,                  // 结束音高
  "instrument": "Acoustic Grand Piano",
  "chord": "C major"
}
```

### 曲线（Curve）

```json
{
  "type": "curve",
  "start_x": 0.0,
  "start_y": 0.5,
  "end_x": 0.1,
  "end_y": 0.6,
  "control_x": 0.05,             // 贝塞尔曲线控制点X
  "control_y": 0.55,             // 贝塞尔曲线控制点Y
  "curve_points": [              // 曲线上的点（用于精确绘制）
    [0.0, 0.5],
    [0.01, 0.505],
    ...
  ],
  "linewidth": 3.0,
  "color": [0.9, 0.9, 0.1],
  "alpha": 0.8,
  "is_curve": true,
  "pitch1": 64,
  "pitch2": 72,
  "instrument": "Acoustic Grand Piano",
  "chord": "C major"
}
```

## 形状（Shapes）

### 圆形形状（Circle）

```json
{
  "type": "circle",
  "center_x": 0.5,               // 圆心X坐标
  "center_y": 0.5,               // 圆心Y坐标
  "radius": 0.1,                  // 半径
  "color": [0.9, 0.9, 0.1],
  "alpha": 0.3,                   // 通常较低，作为背景
  "filled": true,
  "linewidth": 0,
  "chord": "C major"
}
```

### 三角形形状（Triangle）

```json
{
  "type": "triangle",
  "center_x": 0.5,
  "center_y": 0.5,
  "radius": 0.1,                  // 外接圆半径
  "color": [0.2, 0.4, 0.9],
  "alpha": 0.3,
  "filled": true,
  "linewidth": 0,
  "chord": "A minor"
}
```

### 方形形状（Square）

```json
{
  "type": "square",
  "center_x": 0.5,               // 中心X坐标
  "center_y": 0.5,               // 中心Y坐标
  "width": 0.2,                   // 宽度
  "height": 0.2,                  // 高度
  "color": [0.5, 0.2, 0.5],
  "alpha": 0.3,
  "filled": true,
  "linewidth": 0,
  "chord": "B diminished"
}
```

## 使用示例

### Python示例：读取并绘制

```python
import json
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 读取JSON文件
with open('test_elements.json', 'r') as f:
    data = json.load(f)

width = data['metadata']['width']
height = data['metadata']['height']

fig, ax = plt.subplots(figsize=(width/100, height/100))
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_aspect('equal')

# 绘制所有元素
for element_group in data['elements']:
    # 绘制点
    for point in element_group['points']:
        if point['type'] == 'circle':
            circle = plt.Circle(
                (point['center_x'], point['center_y']),
                point['radius'],
                color=point['color'],
                alpha=point['alpha'],
                fill=point['filled']
            )
            ax.add_patch(circle)
        elif point['type'] == 'triangle':
            triangle = patches.RegularPolygon(
                (point['center_x'], point['center_y']),
                3,
                radius=point['radius'],
                color=point['color'],
                alpha=point['alpha'],
                fill=point['filled']
            )
            ax.add_patch(triangle)
    
    # 绘制线条
    for line in element_group['lines']:
        if line['is_curve']:
            # 使用curve_points绘制曲线
            curve_x = [p[0] for p in line['curve_points']]
            curve_y = [p[1] for p in line['curve_points']]
            ax.plot(curve_x, curve_y, 
                   color=line['color'], 
                   linewidth=line['linewidth'],
                   alpha=line['alpha'])
        else:
            # 绘制直线
            ax.plot([line['start_x'], line['end_x']],
                   [line['start_y'], line['end_y']],
                   color=line['color'],
                   linewidth=line['linewidth'],
                   alpha=line['alpha'])
    
    # 绘制形状
    for shape in element_group['shapes']:
        if shape['type'] == 'circle':
            circle = plt.Circle(
                (shape['center_x'], shape['center_y']),
                shape['radius'],
                color=shape['color'],
                alpha=shape['alpha'],
                fill=shape['filled']
            )
            ax.add_patch(circle)
        elif shape['type'] == 'triangle':
            triangle = patches.RegularPolygon(
                (shape['center_x'], shape['center_y']),
                3,
                radius=shape['radius'],
                color=shape['color'],
                alpha=shape['alpha'],
                fill=shape['filled']
            )
            ax.add_patch(triangle)
        elif shape['type'] == 'square':
            rect = patches.Rectangle(
                (shape['center_x'] - shape['width']/2,
                 shape['center_y'] - shape['height']/2),
                shape['width'],
                shape['height'],
                color=shape['color'],
                alpha=shape['alpha'],
                fill=shape['filled']
            )
            ax.add_patch(rect)

plt.show()
```

## 自动生成

每次运行 `visualize_music.py` 时，如果指定了 `--elements_json` 参数，或者有输出文件，会自动生成对应的 `*_elements.json` 文件。

```bash
# 自动生成 test_elements.json
python visualize_music.py --midi test.mid --output test.png

# 指定JSON文件名
python visualize_music.py --midi test.mid --output test.png --elements_json custom_name.json
```

## 注意事项

1. **坐标系统**: 所有坐标都是归一化的 [0, 1]，需要乘以画布尺寸转换为像素
2. **时间点**: 每个时间点记录在该时刻**新增**的图形元素
3. **累积性**: 要重现完整图像，需要绘制从开始到当前时间点的所有元素
4. **颜色格式**: RGB值范围是 [0, 1]，不是 [0, 255]
5. **半径vs尺寸**: 
   - 圆形：使用 `radius`
   - 三角形：使用 `radius`（外接圆半径）
   - 方形：使用 `width` 和 `height`

