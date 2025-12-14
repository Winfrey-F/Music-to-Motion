# 音乐可视化系统使用说明

## 概述

这是一个基于规则的音乐可视化系统，根据MIDI文件中的音符特征，按照时间顺序一笔一笔地绘制图像。系统实现了以下视觉元素与音乐特征的映射：

### 1. Point（点）- 节拍或脉冲
- **小点**: 轻、快、敏捷（如拨弦）
- **大点**: 重、有重量感（如定音鼓）
- **圆形点**: 柔和、平静
- **角形点**: 紧张、尖锐、有攻击性
- **实心点**: 确定的节拍，强攻击
- **空心点**: 回声，微弱的节拍

### 2. Line（线）- 方向、运动、张力
- **水平线**: 平静、稳定
- **垂直线**: 活跃、向上运动
- **对角线**: 动态、戏剧性
- **曲线**: 柔和、流畅、抒情
- **线条粗细**: 对应力度/音量

### 3. Plane/Shape（平面/形状）- 情感质量和结构和谐
- **圆形**: 和谐、完整、平静（大调）
- **三角形**: 紧张、冲突、能量（小调）
- **方形**: 稳定、理性、坚固（减/增和弦）
- **实心形状**: 重的情感质量
- **空心形状**: 透明的和谐

### 4. Color（颜色）- 音色、情感温度
- **黄色**: 尖锐、外向、有活力（如小号、小提琴）
- **蓝色**: 深沉、内向、平静（如大提琴、管风琴）
- **红色**: 强大、温暖、成熟（如鼓、号角）
- **绿色**: 平衡、静态、平和（默认）

### 5. Spatial Logic（空间逻辑）
- **水平位置（X轴）**: 时间（左到右）
- **垂直位置（Y轴）**: 音高（下到上）
- **中心区域**: 平衡、平静
- **角落**: 最高张力

## 使用方法

### 基本用法

#### 1. 从MIDI文件直接生成静态图像（自动提取特征）

```bash
python visualize_music.py --midi test.mid --output output.png
```

**注意**: 默认会自动重新运行 `extract_features.py` 提取特征，确保MIDI文件更新后特征也会更新。

#### 2. 生成动画（展示逐笔绘制过程）

```bash
python visualize_music.py --midi test.mid --output output.gif --animated
```

#### 3. 生成图形元素JSON文件（记录每个时间点的坐标和形状）

```bash
python visualize_music.py --midi test.mid --output output.png --elements_json elements.json
```

如果不指定 `--elements_json`，会自动生成 `output_elements.json`。

#### 4. 禁用自动特征提取（使用已有特征文件）

```bash
python visualize_music.py --midi test.mid --output output.png --no_auto_extract
```

#### 5. 指定随机种子（确保结果可重现）

```bash
# 使用默认种子（42），每次生成结果相同
python visualize_music.py --midi test.mid --output output.png

# 使用自定义种子，生成不同的随机布局
python visualize_music.py --midi test.mid --output output.png --random_seed 123
```

#### 6. 从已提取的特征文件生成可视化

```bash
python visualize_music.py \
    --events_json test_events.json \
    --time_series_csv test_time_series.csv \
    --measure_chords_json test_measure_chords.json \
    --output output.png
```

### 参数说明

- `--midi`: MIDI文件路径
- `--events_json`: 事件JSON文件路径（从extract_features.py生成）
- `--time_series_csv`: 时间序列CSV文件路径
- `--measure_chords_json`: 小节级和弦JSON文件路径
- `--output`: 输出文件路径（支持.png, .gif, .mp4）
- `--width`: 图像宽度（像素，默认1920）
- `--height`: 图像高度（像素，默认1080）
- `--animated`: 创建动画可视化
- `--animation_interval`: 动画每帧间隔（毫秒，默认50）
- `--elements_json`: 保存图形元素信息的JSON文件路径（自动生成如果未指定）
- `--no_auto_extract`: 禁用自动特征提取（默认会自动重新提取）
- `--random_seed`: 随机种子值（默认42），用于确保每次生成结果一致。使用相同的种子值会产生完全相同的可视化结果

### 完整工作流程示例

```bash
# 步骤1: 提取MIDI特征
python extract_features.py test.mid --out_prefix test

# 步骤2: 生成静态可视化
python visualize_music.py --midi test.mid --output test_static.png

# 步骤3: 生成动画可视化
python visualize_music.py --midi test.mid --output test_animated.gif --animated
```

## 代码结构

### 主要类

1. **MusicVisualizer**: 基础可视化器
   - `draw_point()`: 绘制点
   - `draw_line()`: 绘制线条
   - `draw_shape()`: 绘制形状
   - `visualize_events()`: 可视化所有事件

2. **AnimatedMusicVisualizer**: 动画可视化器（继承自MusicVisualizer）
   - `prepare_animation()`: 准备动画数据
   - `animate_frame()`: 绘制单帧
   - `create_animation()`: 创建动画

### 核心函数

- `get_color_for_instrument()`: 根据乐器获取颜色
- `get_color_for_chord()`: 根据和弦调整颜色
- `normalize_pitch()`: 音高归一化
- `normalize_velocity()`: 力度归一化
- `normalize_time()`: 时间归一化

## 规则映射细节

### 点的大小和形状
- 大小 = 力度 × 基础大小 + 时长影响
- 形状：短音符/鼓 → 角形；长音符 → 圆形
- 实心/空心：力度 > 80 → 实心

### 线条类型
- 音高变化 < 3 半音 → 直线
- 音高变化 ≥ 3 半音 → 曲线（贝塞尔曲线）
- 线条粗细 = 平均力度 × 5 + 1

### 形状选择
- 大调 → 圆形
- 小调 → 三角形
- 减/增和弦 → 方形
- 七和弦根据质量选择形状

### 颜色映射
- 根据乐器类型选择基础颜色
- 根据和弦质量调整颜色
- 透明度 = 力度归一化值

## 注意事项

1. **结果可重现性**: 
   - 默认使用随机种子42，确保每次运行生成相同的可视化结果
   - 如需不同的随机布局，可通过`--random_seed`参数指定不同的种子值
   - 随机性主要用于：点的位置偏移、事件过滤决策等

2. **动画格式**: 
   - GIF格式使用Pillow writer（已包含）
   - MP4格式需要ffmpeg（可选）

3. **性能**: 
   - 对于长MIDI文件，动画可能较大
   - 可以通过调整`animation_interval`控制动画速度

4. **依赖**: 
   - matplotlib
   - numpy
   - pandas（如果使用JSON/CSV输入）
   - pillow（用于GIF动画）

## 示例输出

生成的图像将包含：
- 按时间顺序排列的点（每个音符）
- 连接同一轨道的线条（旋律线）
- 背景形状（和弦块）
- 颜色编码（乐器/和弦）

## 图形元素JSON文件

系统会自动生成一个JSON文件，记录每个时间点的所有图形元素的坐标和形状信息。这个文件可以用于：

- 在其他系统中重现可视化
- 分析音乐与视觉的对应关系
- 导出到其他格式（SVG、PDF等）

详细格式说明请参考 `ELEMENTS_JSON_FORMAT.md`。

### JSON文件结构示例

```json
{
  "metadata": {
    "width": 1920,
    "height": 1080,
    "duration": 7.2,
    "min_pitch": 41,
    "max_pitch": 74
  },
  "elements": [
    {
      "time": 0.0,
      "points": [
        {
          "type": "circle",
          "center_x": 0.1,
          "center_y": 0.5,
          "radius": 0.02,
          "color": [0.9, 0.9, 0.1],
          ...
        }
      ],
      "lines": [...],
      "shapes": [...]
    }
  ]
}
```

## 扩展建议

1. 添加更多乐器颜色映射
2. 自定义形状规则
3. 添加3D可视化
4. 支持实时MIDI输入
5. 添加交互式可视化
6. 从JSON文件生成SVG/PDF格式

