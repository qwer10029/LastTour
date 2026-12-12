extends SceneTree

## 回归检查（BUG D）：室内杂物把玩家「关」在角落 —— 废弃指挥部的废料够不着、备件藏匿点右侧进不去。
## 格子层面的连通性一直没问题（4 邻接 BFS 从门口都能到）；问题在于：
##   1) 移动只做「整步」碰撞：斜着走或者离通道口差几个像素，整步被挡就原地不动，1 格宽的缺口和转角走不过去；
##   2) 物资只在「压在障碍格上」时才挪位，被围死的口袋格里的物资不会被挪出来；
##   3) K-142 这类「室内无杂物」据点：清空后下一次 ensure_foot_layout 又按种子生成障碍 → 看不见的墙。
## 本检查对大量生成的室内布局 + 存档里的真实布局逐一验证：
##   A) 门口及门内一格不被杂物占用（新生成的布局）；
##   B) 资源刷新点都在门口可达的格子里；任意格子上的物资经 reachable_foot_local 都会落到可达格；
##   C) 模拟真实按键（只按一个方向键、进入下一格就改按下一个方向）从门口走到每一个可达格，
##      用 FootMovement.step（与 main._process_foot 相同）；全部能走到，且到达物资拾取半径；
##   D) 「不卡角」：在每个可达格内的多个站位，按住朝向相邻可达格的方向键，1.5 秒内必须进入该格；
##   E) K-142 室内碰撞为空（与绘制一致）。
## LT_FOOT_LEGACY=1 时改用旧的整步移动、不挪物资，用来演示修复前会失败。
## LT_REACH_SAVES=<run_save.json,...> 可额外检查真实存档里的所有室内。
## 运行：XDG_DATA_HOME=<临时目录> godot --headless --path . --script res://tools/interior_reachability_checks.gd

## 与 WorldMapData.FOOT_TILE_SIZE 一致（运行时校验）。
const TILE := 28.0
const DT := 1.0 / 30.0
const PICKUP_RADIUS := 30.0

## 从存档里摘出的两处真实布局（exec_ending_bk_1d_day6：废弃指挥部 cell 354、车库/备件藏匿点 cell 286）。
const FIXTURES := {
	"1d_command_post_354": [
		"......#.......",
		"............##",
		".....#........",
		"..#.#.....#...",
		".....##.......",
		".#.......#...#",
		"....#.........",
		"..............",
		".#....#.......",
		"#.......#.....",
	],
	"1d_garage_286": [
		"......#.#.....",
		".....##.......",
		".........#....",
		"...#........#.",
		"......#....#..",
		"..............",
		".#.........#.#",
		"....#.........",
		"..#........##.",
		".##.......#...",
	],
}

## 运行时加载：脚本编译期还没有 StoryData 等 autoload，不能静态引用 WorldMapData。
var WMD: GDScript
var _failures: Array[String] = []
var _legacy := false
var _layouts_checked := 0
var _fixtures_checked := 0
var _marian_checked := 0
var _walks := 0
var _snag_probes := 0


func _initialize() -> void:
	call_deferred("_run")


func _expect(condition: bool, message: String) -> void:
	if not condition:
		if _failures.size() < 60:
			print("FAIL: ", message)
		_failures.append(message)


func _run() -> void:
	await process_frame
	WMD = load("res://scripts/world_map_data.gd")
	_expect(float(WMD.FOOT_TILE_SIZE) == TILE, "FOOT_TILE_SIZE changed; update TILE")
	_legacy = OS.get_environment("LT_FOOT_LEGACY") == "1"
	if _legacy:
		print("note: LT_FOOT_LEGACY=1 → old whole-step movement, no loot relocation (expected to FAIL)")
	for name in FIXTURES.keys():
		_check_fixture(str(name), FIXTURES[name])
	_check_generated_maps()
	_check_saved_maps()
	_check_marian_cleared()
	print("layouts=%d walks=%d snag_probes=%d" % [_layouts_checked, _walks, _snag_probes])
	_expect(_fixtures_checked == FIXTURES.size(), "saved-layout fixtures did not all run (%d)" % _fixtures_checked)
	_expect(_marian_checked > 0, "no K-142 interior was generated to check")
	_expect(_layouts_checked >= 20, "too few interiors were checked (%d)" % _layouts_checked)
	if _failures.is_empty():
		print("interior_reachability_checks: PASS")
		quit(0)
	else:
		print("interior_reachability_checks: FAIL (%d)" % _failures.size())
		quit(1)


# ---------------------------------------------------------------- layouts

func _fixture_blocked(rows_text: Array) -> Dictionary:
	var blocked: Dictionary = {}
	for y in rows_text.size():
		var line := str(rows_text[y])
		for x in line.length():
			if line[x] == "#":
				blocked[Vector2i(x, y)] = true
	return blocked


func _check_fixture(name: String, rows_text: Array) -> void:
	var cols := str(rows_text[0]).length()
	var rows := rows_text.size()
	var blocked := _fixture_blocked(rows_text)
	# 用一张只有一个室内格的地图走 WorldMapData 的真实接口。
	var map: Object = WMD.new()
	var foot_blocked: Array = []
	for tile in blocked.keys():
		foot_blocked.append({"x": tile.x, "y": tile.y})
	map.cells.clear()
	map.cells.append({
		"kind": "district",
		"coord": Vector2i.ZERO,
		"foot_grid_cols": cols,
		"foot_grid_rows": rows,
		"foot_blocked": foot_blocked,
		"story_id": "",
	})
	map.columns = 1
	map.rows = 1
	_check_layout(name, map, 0, [])
	_fixtures_checked += 1


func _check_generated_maps() -> void:
	var count := int(OS.get_environment("LT_REACH_MAPS")) if OS.get_environment("LT_REACH_MAPS") != "" else 6
	for i in count:
		var layer := (i % 3) + 1
		var final_layer := layer == 3
		seed(1000 + i)
		var map: Object = WMD.new()
		map.generate(24, 18, Vector2i(720, 720), 0, final_layer, false, Callable(), 1.0)
		root.get_node("StoryData").ensure_story_districts(map, layer)
		for index in map.cells.size():
			if not map.is_district(index):
				continue
			var cell: Dictionary = map.get_cell(index)
			map.ensure_foot_layout(index)
			# A) 门口与门内一格保持空地（新生成布局）。
			if not WMD.foot_obstacles_cleared(cell):
				var door: Vector2i = map.get_foot_door_tile(index)
				var inward: Vector2i = door + (Vector2i(0, 1) if door.y == 0 else Vector2i(0, -1))
				var bset := FootMovement.blocked_set_from_cell(cell)
				_expect(not bset.has(door), "map%d cell %d: door tile %s is blocked" % [i, index, door])
				_expect(not bset.has(inward), "map%d cell %d: tile inside the door %s is blocked" % [i, index, inward])
			var spawns: Array = []
			for raw in cell.get("resource_spawns", []):
				spawns.append(_spawn_local(map, index, raw))
			_check_layout("map%d/cell%d(%s)" % [i, index, str(cell.get("building_type", ""))], map, index, spawns)


func _check_saved_maps() -> void:
	var raw_list := OS.get_environment("LT_REACH_SAVES")
	if raw_list == "":
		return
	for path in raw_list.split(",", false):
		var text := FileAccess.get_file_as_string(path)
		var parsed: Variant = JSON.parse_string(text)
		if not (parsed is Dictionary) or not (parsed as Dictionary).has("map"):
			print("note: cannot read map from ", path)
			continue
		var map: Object = WMD.new()
		map.load_from_dictionary(parsed["map"])
		for index in map.cells.size():
			if not map.is_district(index):
				continue
			var cell: Dictionary = map.get_cell(index)
			var spawns: Array = []
			for raw in cell.get("resource_spawns", []):
				var local := _spawn_local(map, index, raw)
				# 旧存档里的刷新点可能在口袋格里：游戏里 _fix_district_pickup_positions 会挪；这里同样挪。
				if not _legacy:
					local = map.reachable_foot_local(index, local)
				spawns.append(local)
			_check_layout("%s/cell%d" % [path.get_base_dir().get_file(), index], map, index, spawns)


func _check_marian_cleared() -> void:
	for attempt in 12:
		seed(4242 + attempt)
		var map: Object = WMD.new()
		map.generate(24, 18, Vector2i(720, 720), 0, false, false, Callable(), 1.0)
		root.get_node("StoryData").ensure_story_districts(map, 2)
		for index in map.cells.size():
			if not map.is_district(index):
				continue
			var cell: Dictionary = map.get_cell(index)
			if str(cell.get("story_id", "")) != WMD.MARIAN_STORY_ID:
				continue
			_marian_checked += 1
			# 绘制、门口坐标、碰撞都会调 ensure_foot_layout；调完之后碰撞仍应为空。
			map.ensure_foot_layout(index)
			map.get_foot_origin(index)
			map.get_foot_door_tile(index)
			var n := (cell.get("foot_blocked", []) as Array).size()
			_expect(n == 0, "K-142 interior is drawn without obstacles but still has %d collision tiles" % n)
			# 读档：序列化 → 反序列化后也不能长回障碍。
			var copy: Object = WMD.new()
			copy.load_from_dictionary(map.to_dictionary())
			copy.ensure_foot_layout(index)
			var n2 := (copy.get_cell(index).get("foot_blocked", []) as Array).size()
			_expect(n2 == 0, "K-142 interior regrew %d collision tiles after save/load" % n2)
		if _marian_checked > 0:
			return


## resource_spawns 存的是相对区块左上角的坐标（main._spawn_resources：cell_rect.position + spawn）。
func _spawn_local(map: Object, index: int, raw: Variant) -> Vector2:
	var rect: Rect2 = map.cell_rect(index)
	var origin: Vector2 = map.get_foot_origin(index)
	return rect.position + _spawn_world(raw) - origin


func _spawn_world(raw: Variant) -> Vector2:
	if raw is Vector2:
		return raw
	if raw is Dictionary:
		return Vector2(float(raw.get("x", 0.0)), float(raw.get("y", 0.0)))
	return Vector2.ZERO


# ---------------------------------------------------------------- per-layout checks

func _check_layout(label: String, map: Object, index: int, loot_locals: Array) -> void:
	_layouts_checked += 1
	var cell: Dictionary = map.get_cell(index)
	var cols: int = maxi(int(cell.get("foot_grid_cols", 1)), 1)
	var rows: int = maxi(int(cell.get("foot_grid_rows", 1)), 1)
	var blocked := FootMovement.blocked_set_from_cell(cell)
	var area := Vector2(cols * TILE, rows * TILE)
	var door: Vector2i = map.get_foot_door_tile(index)
	var reachable: Dictionary = WMD.foot_reachable_tiles(cols, rows, blocked, door)
	_expect(not reachable.is_empty(), "%s: door tile %s is not walkable" % [label, door])
	if reachable.is_empty():
		return
	var is_blocked := func(local: Vector2) -> bool:
		return FootMovement.is_local_blocked(local, area, cols, rows, blocked, TILE)

	# B) 资源点在可达格；任意格（含障碍格、口袋格）的物资经过挪位后都在可达格。
	for loot in loot_locals:
		var lt := _tile_of(loot)
		_expect(reachable.has(lt), "%s: loot at %s (tile %s) is not reachable from the door" % [label, loot, lt])
	if not _legacy:
		for x in cols:
			for y in rows:
				var c := _center(Vector2i(x, y))
				var fixed: Vector2 = map.reachable_foot_local(index, c, reachable)
				_expect(reachable.has(_tile_of(fixed)), "%s: loot on tile (%d,%d) was not moved to a reachable tile" % [label, x, y])

	# C) 从门口用「单方向键」走到每一个可达格（以及每个物资的拾取半径内）。
	var start := _center(door)
	for raw_tile in reachable.keys():
		var target: Vector2i = raw_tile
		if target == door:
			continue
		var ok := _walk(start, door, target, _center(target), reachable, area, is_blocked, 8.0)
		_expect(ok, "%s: walking from the door %s cannot reach tile %s" % [label, door, target])
	for loot in loot_locals:
		var lt := _tile_of(loot)
		if not reachable.has(lt):
			continue
		var ok := _walk(start, door, lt, loot, reachable, area, is_blocked, PICKUP_RADIUS - 2.0)
		_expect(ok, "%s: walking from the door cannot get within pickup range of loot %s" % [label, loot])

	# D) 不卡角：可达格内各站位，按住朝向相邻可达格的方向键 1.5 秒内要进入该格。
	var dirs: Array[Vector2i] = [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
	var offsets: Array[float] = [-10.0, -5.0, 0.0, 5.0, 10.0]
	for raw_tile in reachable.keys():
		var tile: Vector2i = raw_tile
		for d in dirs:
			var nb := tile + d
			if not reachable.has(nb):
				continue
			for ox in offsets:
				for oy in offsets:
					var p := _center(tile) + Vector2(ox, oy)
					if bool(is_blocked.call(p)):
						continue
					_snag_probes += 1
					var entered := false
					var pos := p
					for i in int(1.5 / DT):
						pos = _step(pos, Vector2(d), area, is_blocked)
						if _tile_of(pos) == nb:
							entered = true
							break
					_expect(entered, "%s: standing at %s in %s and holding %s never enters %s" % [label, p, tile, d, nb])


func _walk(
	start: Vector2,
	start_tile: Vector2i,
	target_tile: Vector2i,
	goal: Vector2,
	reachable: Dictionary,
	area: Vector2,
	is_blocked: Callable,
	radius: float,
) -> bool:
	_walks += 1
	var pos := start
	var path := _bfs_path(start_tile, target_tile, reachable)
	if path.is_empty():
		return false
	var idx := 0
	var max_frames := int(30.0 / DT)
	for frame in max_frames:
		if pos.distance_to(goal) <= radius:
			return true
		var here := _tile_of(pos)
		while idx < path.size() - 1 and path.find(here) >= idx:
			idx = path.find(here) + 1
			if idx >= path.size():
				idx = path.size() - 1
				break
		var aim := goal if here == target_tile else _center(path[idx])
		var delta := aim - pos
		# 真人一次只按一个方向键：取分量大的那个轴。
		var input := Vector2(signf(delta.x), 0.0) if absf(delta.x) >= absf(delta.y) else Vector2(0.0, signf(delta.y))
		if delta.length() < 0.5:
			return pos.distance_to(goal) <= radius
		pos = _step(pos, input, area, is_blocked)
	return pos.distance_to(goal) <= radius


func _step(pos: Vector2, input: Vector2, area: Vector2, is_blocked: Callable) -> Vector2:
	if _legacy:
		return FootMovement.step_legacy(pos, input, DT, area, is_blocked)
	return FootMovement.step(pos, input, DT, area, is_blocked)


func _bfs_path(from: Vector2i, to: Vector2i, reachable: Dictionary) -> Array[Vector2i]:
	var prev: Dictionary = {from: from}
	var queue: Array[Vector2i] = [from]
	var dirs: Array[Vector2i] = [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
	while not queue.is_empty():
		var cur: Vector2i = queue.pop_front()
		if cur == to:
			break
		for d in dirs:
			var nb: Vector2i = cur + d
			if reachable.has(nb) and not prev.has(nb):
				prev[nb] = cur
				queue.append(nb)
	var path: Array[Vector2i] = []
	if not prev.has(to):
		return path
	var cur2 := to
	while cur2 != from:
		path.push_front(cur2)
		cur2 = prev[cur2]
	path.push_front(from)
	return path


func _center(tile: Vector2i) -> Vector2:
	return Vector2(tile.x * TILE + TILE * 0.5, tile.y * TILE + TILE * 0.5)


func _tile_of(local: Vector2) -> Vector2i:
	return Vector2i(int(floorf(local.x / TILE)), int(floorf(local.y / TILE)))
