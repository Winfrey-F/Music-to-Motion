"""
音乐可视化示例脚本
演示如何使用visualize_music模块
"""

from visualize_music import visualize_from_midi, visualize_from_json

# 示例1: 从MIDI文件生成静态图像
print("=" * 50)
print("示例1: 从MIDI文件生成静态图像")
print("=" * 50)
visualize_from_midi(
    midi_path="test.mid",
    output_path="example_static.png",
    width=1920,
    height=1080
)

# 示例2: 从MIDI文件生成动画（如果文件较大，可能需要一些时间）
print("\n" + "=" * 50)
print("示例2: 从MIDI文件生成动画")
print("=" * 50)
print("注意: 动画生成可能需要一些时间...")
try:
    visualize_from_midi(
        midi_path="test.mid",
        output_path="example_animated.gif",
        width=1920,
        height=1080,
        animated=True,
        animation_interval=100  # 每帧100毫秒
    )
except Exception as e:
    print(f"动画生成失败: {e}")
    print("这可能是正常的，取决于系统配置")

# 示例3: 从已提取的特征文件生成可视化
print("\n" + "=" * 50)
print("示例3: 从JSON/CSV文件生成可视化")
print("=" * 50)
try:
    visualize_from_json(
        events_json_path="test_events.json",
        time_series_csv_path="test_time_series.csv",
        beat_chords_json_path="test_beat_chords.json",
        measure_chords_json_path="test_measure_chords.json",
        output_path="example_from_json.png",
        width=1920,
        height=1080
    )
except FileNotFoundError as e:
    print(f"文件未找到: {e}")
    print("请先运行 extract_features.py 生成特征文件")

print("\n" + "=" * 50)
print("示例完成！")
print("=" * 50)

