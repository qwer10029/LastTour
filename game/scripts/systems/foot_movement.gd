class_name FootMovement
extends RefCounted

## 室内步行的碰撞与移动（BUG D）。
## 以前每帧只尝试「整步」移动：斜向或贴着障碍角走时整步被挡就原地不动，
## 角色在 1 格宽的通道口差几个像素对不齐就像被「看不见的墙」挡住，
## 玩家会觉得被杂物关在角落（废弃指挥部的废料、备件藏匿点右侧）。
## 现在：整步被挡 → 先沿单轴滑动 → 仍被挡时在垂直方向小幅「对齐通道口」（转角辅助）。
## 碰撞判定本身不变（中心 + 上下左右 6px 探针，按 28px 格判断），
## 和 WorldMapData 的格子连通性一致：4 邻接可走的两格之间总能走过去。

const SPEED := 96.0
const PROBE := 6.0
const EDGE_MARGIN := 8.0
## 转角辅助最多向垂直方向找多远的通道口（不到半格，不会把人“吸”进别的通道）。
const CORNER_ASSIST_PX := 13.0
const CORNER_ASSIST_STEP := 1.0

const _PROBE_OFFSETS: Array[Vector2] = [
	Vector2.ZERO, Vector2(-PROBE, 0.0), Vector2(PROBE, 0.0), Vector2(0.0, -PROBE), Vector2(0.0, PROBE),
]


## 把 cell["foot_blocked"]（Vector2i 或 {x,y}）转成集合，供高频查询。
static func blocked_set_from_cell(cell: Dictionary) -> Dictionary:
	var result: Dictionary = {}
	for raw in cell.get("foot_blocked", []):
		if raw is Vector2i:
			result[raw] = true
		elif raw is Dictionary:
			result[Vector2i(int(raw.get("x", 0)), int(raw.get("y", 0)))] = true
	return result


## 室内本地坐标（相对 foot_origin）是否被挡。与旧的 main._is_foot_blocked_at 判定完全一致。
static func is_local_blocked(local: Vector2, area_size: Vector2, cols: int, rows: int, blocked: Dictionary, tile_size: float) -> bool:
	if local.x < 0.0 or local.y < 0.0 or local.x >= area_size.x or local.y >= area_size.y:
		return true
	for offset in _PROBE_OFFSETS:
		var p: Vector2 = local + offset
		if p.x < 0.0 or p.y < 0.0 or p.x >= area_size.x or p.y >= area_size.y:
			continue
		var tile := Vector2i(
			clampi(int(p.x / tile_size), 0, cols - 1),
			clampi(int(p.y / tile_size), 0, rows - 1),
		)
		if blocked.has(tile):
			return true
	return false


static func clamp_local(local: Vector2, area_size: Vector2) -> Vector2:
	return Vector2(
		clampf(local.x, EDGE_MARGIN, area_size.x - EDGE_MARGIN),
		clampf(local.y, EDGE_MARGIN, area_size.y - EDGE_MARGIN),
	)


## 旧行为（仅供回归检查对照）：整步被挡就不动。
static func step_legacy(pos: Vector2, input_vector: Vector2, delta: float, area_size: Vector2, is_blocked: Callable) -> Vector2:
	var next := clamp_local(pos + input_vector * SPEED * delta, area_size)
	if not bool(is_blocked.call(next)):
		return next
	return pos


## 新行为：整步 → 单轴滑动 → 转角辅助。返回新的本地坐标（被完全挡住时返回原坐标）。
static func step(pos: Vector2, input_vector: Vector2, delta: float, area_size: Vector2, is_blocked: Callable) -> Vector2:
	if input_vector == Vector2.ZERO or delta <= 0.0:
		return pos
	var motion := input_vector * SPEED * delta
	var full := clamp_local(pos + motion, area_size)
	if full != pos and not bool(is_blocked.call(full)):
		return full
	# 单轴滑动：先试分量大的轴。
	var axes: Array[Vector2] = []
	if absf(motion.x) >= absf(motion.y):
		axes = [Vector2(motion.x, 0.0), Vector2(0.0, motion.y)]
	else:
		axes = [Vector2(0.0, motion.y), Vector2(motion.x, 0.0)]
	for axis_motion in axes:
		if axis_motion == Vector2.ZERO:
			continue
		var slid := clamp_local(pos + axis_motion, area_size)
		if slid != pos and not bool(is_blocked.call(slid)):
			return slid
	# 转角辅助：沿想走的轴被挡时，在垂直方向找最近的、能继续前进的位置，朝它挪一点。
	var max_nudge := SPEED * delta
	for axis_motion in axes:
		if axis_motion == Vector2.ZERO:
			continue
		var perp := Vector2(-axis_motion.y, axis_motion.x).normalized()
		var k := CORNER_ASSIST_STEP
		while k <= CORNER_ASSIST_PX + 0.001:
			for side in [1.0, -1.0]:
				var shifted := clamp_local(pos + perp * side * k, area_size)
				if not _segment_clear(pos, shifted, is_blocked):
					continue
				var ahead := clamp_local(shifted + axis_motion, area_size)
				if ahead == shifted or bool(is_blocked.call(ahead)):
					continue
				var nudge_len := minf(max_nudge, k)
				var nudged := clamp_local(pos + perp * side * nudge_len, area_size)
				if nudged != pos and not bool(is_blocked.call(nudged)):
					return nudged
			k += CORNER_ASSIST_STEP
	return pos


static func _segment_clear(from: Vector2, to: Vector2, is_blocked: Callable) -> bool:
	var dist := from.distance_to(to)
	var steps := maxi(int(ceilf(dist / 1.0)), 1)
	for i in range(1, steps + 1):
		if bool(is_blocked.call(from.lerp(to, float(i) / float(steps)))):
			return false
	return true
