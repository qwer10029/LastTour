extends SceneTree

## 回归检查（第 18 批：BUG G / F / E + 小问题）。
##   G) 雷霆战后 L3 日夜钟冻结（终端阶段）以及通信终端打开时，体力不下降；正常探索仍下降。
##   F) 日夜钟被雷霆 / 终端冻结时，关背包（两条关闭路径）和关 M 地图都不能把它解冻 ——
##      以前黄昏倒数被冻在几秒，关背包后倒数跑完直接开了普通夜战。冻结时按 Esc 打开暂停菜单。
##   E) 主菜单「继续游戏」：点下后同一帧就锁住按钮、下一帧读取遮罩已上屏，然后才切场景；
##      电梯第三次修复：先出「正在前往第 N 层」遮罩，再生成新层，最后遮罩淡出。
##   小) 电梯控制台标签：每次修复都把室内画布标脏（以前停在 0/3）；
##       结算单系统日志接受 PackedStringArray（以前一直空白）；
##       车辆损毁结算不做夜末回收（以前「携带物品」把布防消耗原样加回，显示的是开战前的旧背包）。
## 运行：XDG_DATA_HOME=<临时目录> godot --headless --path . --script res://tools/terminal_freeze_ui_checks.gd

var _failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _expect(condition: bool, message: String) -> void:
	if not condition:
		_failures.append(message)
		print("FAIL: ", message)


func _transition() -> Node:
	return root.get_node_or_null("RunTransition")


func _covering() -> bool:
	var t := _transition()
	return t != null and bool(t.is_covering())


func _wait_uncovered(max_frames: int) -> void:
	for i in max_frames:
		if not _covering():
			return
		await process_frame


func _physics_frames(n: int) -> void:
	for i in n:
		await physics_frame


func _wait_for_day_scene(max_frames: int, previous_id: int = 0) -> Node:
	for i in max_frames:
		await process_frame
		var scene := current_scene
		if scene == null or scene.get_instance_id() == previous_id or not scene.has_method("_tick_survival"):
			continue
		if scene.get("_map") != null and is_instance_valid(scene.get("time_system")) and scene.get("_survival") != null:
			return scene
	return null


func _run() -> void:
	await process_frame
	root.get_node("GameManager").start_day_exploration(null)
	var day: Node = await _wait_for_day_scene(3000)
	_expect(day != null, "day scene should load")
	if day == null:
		_finish()
		return
	await _wait_uncovered(3000)
	await _physics_frames(5)

	_check_bug_g(day)
	await _check_bug_g_frames(day)
	await _check_bug_f(day)
	await _check_elevator(day)
	_check_summary_log(day)
	await _check_vehicle_destroyed_salvage()
	await _check_continue_feedback(day)
	_finish()


func _reset_sequence(day: Node) -> void:
	day._thunder_terminal_sequence_active = false
	day._thunder_leiting_defeated = false
	day._current_layer = 1
	if is_instance_valid(day._communication_terminal):
		day._communication_terminal.visible = false
	day._game_paused = false
	if is_instance_valid(day._pause_layer):
		day._pause_layer.visible = false
	day.time_system.resume()


func _check_bug_g(day: Node) -> void:
	_expect(day.has_method("_should_pause_day_night_for_terminal_sequence"), "main should expose the terminal freeze predicate")


func _check_bug_g_frames(day: Node) -> void:
	var surv = day._survival
	_reset_sequence(day)
	surv.stamina = 80.0
	await _physics_frames(60)
	_expect(float(surv.stamina) < 79.8, "baseline: exploring should drain stamina (80 → %.3f)" % surv.stamina)

	# 雷霆已击毁、在最终层：日夜钟冻结（终端阶段），体力不该掉。
	day._current_layer = day.total_layers
	day._thunder_leiting_defeated = true
	day._pause_day_night_for_terminal_sequence()
	surv.stamina = 72.0
	await _physics_frames(90)
	_expect(day.time_system.is_paused(), "G: day clock should be frozen after the Thunder win on the final layer")
	_expect(absf(float(surv.stamina) - 72.0) < 0.001, "G: stamina must not drain while the post-boss clock is frozen (72 → %.3f)" % surv.stamina)

	# 终端界面打开（不论阶段）时也不掉。
	_reset_sequence(day)
	day._communication_terminal.visible = true
	surv.stamina = 60.0
	await _physics_frames(60)
	_expect(absf(float(surv.stamina) - 60.0) < 0.001, "G: stamina must not drain while the communication terminal is open (60 → %.3f)" % surv.stamina)
	_reset_sequence(day)


func _check_bug_f(day: Node) -> void:
	_reset_sequence(day)
	var ts = day.time_system
	# 黄昏倒数只剩 8 秒时走到雷霆大门：日夜钟被冻结。
	ts.begin_evening_phase()
	ts.elapsed_in_phase = maxf(float(ts.evening_warning_sec) - 8.0, 0.0)
	day._thunder_terminal_sequence_active = true
	day._pause_day_night_for_terminal_sequence()
	_expect(ts.is_paused(), "F: the gate encounter should freeze the day clock")

	day._open_backpack()
	day._close_backpack()
	_expect(ts.is_paused(), "F: closing the backpack (B / Esc) must keep the frozen clock frozen")
	day._open_backpack()
	day._backpack_ui.hide_backpack()
	day._on_backpack_closed()
	_expect(ts.is_paused(), "F: closing the backpack from its own close button must keep the clock frozen")
	day._open_world_map()
	day._close_world_map()
	await process_frame
	day._on_world_map_closed()
	_expect(ts.is_paused(), "F: closing the map must keep the frozen clock frozen")

	var left_before := float(ts.get_day_remaining_sec())
	await _physics_frames(30)
	_expect(absf(float(ts.get_day_remaining_sec()) - left_before) < 0.001, "F: dusk countdown must not run while frozen")
	_expect(int(ts.phase) == TimeSystem.Phase.EVENING, "F: no night should start while frozen")

	# Esc（真实按键事件）→ 暂停菜单，不开战。
	var scene_before := current_scene
	var esc := InputEventKey.new()
	esc.keycode = KEY_ESCAPE
	esc.physical_keycode = KEY_ESCAPE
	esc.pressed = true
	Input.parse_input_event(esc)
	await process_frame
	await process_frame
	var esc_up := esc.duplicate()
	esc_up.pressed = false
	Input.parse_input_event(esc_up)
	await process_frame
	_expect(bool(day._game_paused), "F: Esc during the frozen gate prompt should open the pause menu")
	_expect(current_scene == scene_before, "F: Esc must not start a fight")
	day._resume_from_pause()
	_expect(ts.is_paused(), "F: resuming from pause keeps the frozen clock frozen")

	ts.start_day(maxi(int(ts.day_index), 1))
	_reset_sequence(day)


func _check_elevator(day: Node) -> void:
	_reset_sequence(day)
	day._backpack.add("scrap", 60)
	var cost: int = day._current_repair_cost()
	day._elevator_repair_progress = 0
	day._overworld_dirty = false
	day._repair_with_material("scrap")
	_expect(int(day._elevator_repair_progress) == 1, "elevator: one repair step should add progress")
	_expect(bool(day._overworld_dirty), "elevator: each repair step must mark the interior canvas dirty so the console label redraws (stuck at 0/3)")

	var layer_before: int = day._current_layer
	day._elevator_repair_progress = cost - 1
	day._repair_with_material("scrap")
	_expect(_covering(), "E: the third repair click should put the travel cover up immediately")
	_expect(int(day._current_layer) == layer_before, "E: the new layer is generated only after the cover is on screen")
	for i in 1200:
		if int(day._current_layer) == layer_before + 1:
			break
		await process_frame
	_expect(int(day._current_layer) == layer_before + 1, "E: the elevator should still advance to the next layer")
	await _wait_uncovered(1200)
	_expect(not _covering(), "E: the travel cover should fade out after the new layer is ready")
	_expect(not bool(day._layer_advance_busy), "E: the layer-advance guard should be released")


func _check_summary_log(day: Node) -> void:
	day._run_end_reason = "vehicle_destroyed"
	var data: Dictionary = day._build_run_summary_data("本局结算")
	day._run_end_reason = ""
	var overlay_script: GDScript = load("res://scripts/ui/run_end_overlay.gd")
	var overlay: Node = overlay_script.new()
	root.add_child(overlay)
	overlay.show_summary(data)
	var text := str(overlay._log_label.text)
	_expect(text.find("车辆在夜间防线崩溃") >= 0, "summary: 系统日志 should list the run-end log lines (got %s)" % JSON.stringify(text))
	overlay.queue_free()


func _check_vehicle_destroyed_salvage() -> void:
	var scene := load("res://scenes/night_td/night_td.tscn") as PackedScene
	_expect(scene != null, "night TD scene should load")
	if scene == null:
		return
	for destroyed in [false, true]:
		var td: Node = scene.instantiate()
		root.add_child(td)
		await process_frame
		td.start_session(10, 1, 1, false, 100.0, 100.0, {"scrap": 20, "wood": 10, "parts": 10, "fuel": 5, "supplies": 5}, {}, 20.0, 100.0)
		await process_frame
		td.set_process(false)
		td._salvage_pending = {"scrap": 3}
		if destroyed:
			td._end_combat_vehicle_destroyed()
			var res: Dictionary = td._last_result
			var scrap := int((res.get("final_backpack_dict", {}) as Dictionary).get("items", {}).get("scrap", -1)) if (res.get("final_backpack_dict", {}) as Dictionary).has("items") else _dict_count(res.get("final_backpack_dict", {}), "scrap")
			_expect(scrap == 20, "vehicle destroyed: no night-end salvage should be added back (scrap 20 → %d)" % scrap)
			_expect((res.get("salvage", {}) as Dictionary).is_empty(), "vehicle destroyed: salvage should be empty")
		else:
			var res2: Dictionary = td._build_result()
			_expect(_dict_count(res2.get("final_backpack_dict", {}), "scrap") == 23, "normal night end should still add salvage (scrap → %d)" % _dict_count(res2.get("final_backpack_dict", {}), "scrap"))
		td.queue_free()
		await process_frame


func _dict_count(raw: Variant, item_id: String) -> int:
	if not (raw is Dictionary):
		return -1
	var d: Dictionary = raw
	if d.has("items") and d["items"] is Dictionary:
		return int((d["items"] as Dictionary).get(item_id, 0))
	if d.has(item_id):
		return int(d[item_id])
	return 0


func _check_continue_feedback(day: Node) -> void:
	_reset_sequence(day)
	_expect(root.get_node("SaveManager").save_game(day.capture_save_data()), "save should succeed")
	root.get_node("GameManager").go_to_main_menu()
	var menu: Node = null
	for i in 300:
		await process_frame
		if current_scene != null and current_scene.get("continue_button") != null:
			menu = current_scene
			break
	_expect(menu != null, "main menu should load")
	if menu == null:
		return
	await process_frame
	var btn: Button = menu.continue_button
	_expect(not btn.disabled, "continue should be enabled with a save")
	btn.emit_signal("pressed")
	_expect(btn.disabled, "E: continue should lock the menu buttons in the same frame")
	_expect(menu.new_game_button.disabled, "E: other menu buttons should be locked while loading")
	_expect(_covering(), "E: the loading cover should be up right after clicking continue")
	_expect(current_scene == menu, "E: the scene change happens only after the cover is drawn")
	var loaded: Node = await _wait_for_day_scene(3000, menu.get_instance_id())
	_expect(loaded != null, "E: continue should still load the day scene")
	await _wait_uncovered(3000)
	_expect(not _covering(), "E: the loading cover should be dismissed after the day scene is ready")


func _finish() -> void:
	if _failures.is_empty():
		print("TERMINAL_FREEZE_UI_CHECKS_OK")
		quit(0)
	else:
		for failure in _failures:
			push_error(failure)
		quit(1)
