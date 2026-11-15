extends CanvasLayer

const SciFiFramePanelScript = preload("res://scripts/ui/sci_fi_frame_panel.gd")

signal strike_completed
signal transfer_completed

enum Phase { HIDDEN, INTRO, UPLOAD, READ, REPORT, CAPTCHA, EVIDENCE_AUDIT, RESULT_FAIL, RESULT_PASS }

const COLOR_ALERT := Color("#ff3d4a")

var _phase: int = Phase.HIDDEN
var _report_choice: String = ""
var _run_layer: int = 3
var _day_index: int = 1
var _run_journal_entries: Array = []
var _backpack_snapshot: Dictionary = {}
var _upload_done: bool = false
var _audit_passed: bool = false

var _dim: ColorRect
var _frame: SciFiFramePanel
var _title_label: Label
var _header_label: Label
var _prompt_header_label: Label
var _body_label: Label
var _log_section: Label
var _log_history: RichTextLabel
var _options_box: VBoxContainer
var _captcha_box: VBoxContainer
var _captcha_slider: HSlider
var _captcha_hint: Label
var _captcha_close_btn: Button
# 拼图验证（用 prepare_for_night.png）：把缺口补齐才算通过。
var _puzzle_area: Control
var _puzzle_full: TextureRect
var _puzzle_gap: ColorRect
var _puzzle_piece: TextureRect
var _puzzle_piece_border: Panel
var _puzzle_target_x: float = 0.0
var _puzzle_solved: bool = false
const PUZZLE_IMG := "res://assets/ui/tutorial/prepare_for_night.png"
# 保持原图 3:2 比例（1536x1024）；拼块为小方块，只占一行高度。
const PUZZLE_W := 432.0
const PUZZLE_H := 288.0
const PUZZLE_PIECE := 72.0          # 方形拼块边长
const PUZZLE_PIECE_Y := 118.0       # 拼块/缺口所在行的 Y（固定，滑块只控制横向）
const PUZZLE_TOL := 12.0            # 对齐容差（像素）
var _primary_btn: Button
var _option_buttons: Array[Button] = []


func _ready() -> void:
	layer = 125
	process_mode = Node.PROCESS_MODE_ALWAYS
	visible = false
	_build_ui()


func _build_ui() -> void:
	_dim = ColorRect.new()
	_dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	_dim.color = Color(0.01, 0.03, 0.06, 0.9)
	_dim.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_dim)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(center)

	_frame = SciFiFramePanelScript.new()
	# 框体按视口收紧，避免在低分辨率(设计基准 1152x648)下超出窗口被裁切。
	var vp := Vector2(1152, 648)
	var view := get_viewport()
	if view != null:
		vp = view.get_visible_rect().size
	var fw := minf(860.0, maxf(vp.x - 60.0, 640.0))
	var fh := minf(632.0, maxf(vp.y - 24.0, 460.0))
	_frame.custom_minimum_size = Vector2(fw, fh)
	center.add_child(_frame)

	_captcha_close_btn = Button.new()
	_captcha_close_btn.name = "CaptchaAuditClose"
	_captcha_close_btn.text = "X"
	_captcha_close_btn.visible = false
	_captcha_close_btn.focus_mode = Control.FOCUS_NONE
	_captcha_close_btn.mouse_filter = Control.MOUSE_FILTER_STOP
	_captcha_close_btn.z_index = 20
	_captcha_close_btn.custom_minimum_size = Vector2(30, 26)
	_captcha_close_btn.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_captcha_close_btn.offset_left = -42.0
	_captcha_close_btn.offset_top = 14.0
	_captcha_close_btn.offset_right = -12.0
	_captcha_close_btn.offset_bottom = 40.0
	HudTheme.apply_sci_fi_terminal_button(_captcha_close_btn, Color("#e87840"))
	_captcha_close_btn.pressed.connect(_on_captcha_close_pressed)
	_frame.add_child(_captcha_close_btn)

	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override("margin_left", 32)
	margin.add_theme_constant_override("margin_top", 28)
	margin.add_theme_constant_override("margin_right", 32)
	margin.add_theme_constant_override("margin_bottom", 28)
	_frame.add_child(margin)

	var root := VBoxContainer.new()
	root.add_theme_constant_override("separation", 12)
	margin.add_child(root)

	_title_label = Label.new()
	_title_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	HudTheme.apply_terminal_title(_title_label)
	root.add_child(_title_label)

	_header_label = Label.new()
	_header_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_header_label.visible = false
	HudTheme.apply_terminal_section(_header_label)
	root.add_child(_header_label)

	var prompt_header := _make_section_label("◈ 终端提示")
	_prompt_header_label = prompt_header
	root.add_child(prompt_header)

	_body_label = Label.new()
	_body_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_body_label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_body_label.custom_minimum_size = Vector2(720, 96)
	HudTheme.apply_terminal_log_label(_body_label)
	root.add_child(_body_label)

	_log_section = _make_section_label("◈ 终端存档")
	_log_section.visible = false
	root.add_child(_log_section)

	_log_history = RichTextLabel.new()
	_log_history.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_log_history.custom_minimum_size = Vector2(720, 180)
	_log_history.scroll_active = true
	_log_history.visible = false
	HudTheme.apply_terminal_log_rich(_log_history)
	root.add_child(_log_history)

	_options_box = VBoxContainer.new()
	_options_box.add_theme_constant_override("separation", 8)
	_options_box.visible = false
	root.add_child(_options_box)

	_captcha_box = VBoxContainer.new()
	_captcha_box.add_theme_constant_override("separation", 8)
	_captcha_box.visible = false
	root.add_child(_captcha_box)

	_captcha_hint = Label.new()
	_captcha_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	HudTheme.apply_terminal_section(_captcha_hint)
	_captcha_box.add_child(_captcha_hint)

	# 拼图区：完整图作底（半透明"残影"）+ 目标缺口（带亮边的暗槽）+ 可滑动的拼块。
	_puzzle_area = Control.new()
	_puzzle_area.custom_minimum_size = Vector2(PUZZLE_W, PUZZLE_H)
	_puzzle_area.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	_puzzle_area.clip_contents = true
	_captcha_box.add_child(_puzzle_area)

	var puzzle_tex := load(PUZZLE_IMG) as Texture2D

	_puzzle_full = TextureRect.new()
	_puzzle_full.texture = puzzle_tex
	_puzzle_full.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_puzzle_full.stretch_mode = TextureRect.STRETCH_SCALE
	_puzzle_full.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_puzzle_full.modulate = Color(1, 1, 1, 0.7)   # 底图清晰可辨，仅缺口处被挖空
	_puzzle_full.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_puzzle_area.add_child(_puzzle_full)

	# 缺口：目标位置的方形暗槽，带亮边，提示"把图块拼到这里"
	_puzzle_gap = ColorRect.new()
	_puzzle_gap.color = Color(0.0, 0.0, 0.0, 0.74)
	_puzzle_gap.size = Vector2(PUZZLE_PIECE, PUZZLE_PIECE)
	_puzzle_gap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_puzzle_area.add_child(_puzzle_gap)

	var gap_border := Panel.new()
	gap_border.name = "GapBorder"
	gap_border.size = Vector2(PUZZLE_PIECE, PUZZLE_PIECE)
	gap_border.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var gap_sb := StyleBoxFlat.new()
	gap_sb.bg_color = Color(0, 0, 0, 0)
	gap_sb.border_color = Color("#6eb8ff")
	gap_sb.set_border_width_all(2)
	gap_sb.draw_center = false
	gap_border.add_theme_stylebox_override("panel", gap_sb)
	_puzzle_gap.add_child(gap_border)

	# 拼块：从完整图中切出目标方块，带边框使其看起来像一块可移动的拼图
	_puzzle_piece = TextureRect.new()
	_puzzle_piece.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_puzzle_piece.stretch_mode = TextureRect.STRETCH_SCALE
	_puzzle_piece.size = Vector2(PUZZLE_PIECE, PUZZLE_PIECE)
	_puzzle_piece.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_puzzle_area.add_child(_puzzle_piece)

	_puzzle_piece_border = Panel.new()
	_puzzle_piece_border.size = Vector2(PUZZLE_PIECE, PUZZLE_PIECE)
	_puzzle_piece_border.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var piece_sb := StyleBoxFlat.new()
	piece_sb.bg_color = Color(0, 0, 0, 0)
	piece_sb.border_color = Color("#ffd27a")
	piece_sb.set_border_width_all(3)
	piece_sb.draw_center = false
	_puzzle_piece_border.add_theme_stylebox_override("panel", piece_sb)
	_puzzle_piece.add_child(_puzzle_piece_border)

	_captcha_slider = HSlider.new()
	_captcha_slider.min_value = 0.0
	_captcha_slider.max_value = 100.0
	_captcha_slider.step = 1.0
	_captcha_slider.value = 0.0
	_captcha_slider.custom_minimum_size = Vector2(PUZZLE_W, 36)
	_captcha_slider.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	_apply_captcha_slider_theme()
	_captcha_slider.value_changed.connect(_on_captcha_value_changed)
	_captcha_box.add_child(_captcha_slider)

	_primary_btn = Button.new()
	_primary_btn.text = "继续"
	_primary_btn.custom_minimum_size = Vector2(300, 46)
	_primary_btn.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	HudTheme.apply_sci_fi_terminal_button(_primary_btn)
	_primary_btn.pressed.connect(_on_primary_pressed)
	root.add_child(_primary_btn)
	_frame.move_child(_captcha_close_btn, _frame.get_child_count() - 1)


func start_flow(run_journal_entries: Array, run_layer: int = 3, day_index: int = 1, backpack_snapshot: Dictionary = {}) -> void:
	_run_journal_entries = run_journal_entries.duplicate(true)
	_backpack_snapshot = backpack_snapshot.duplicate(true)
	_report_choice = ""
	_run_layer = run_layer
	_day_index = day_index
	_upload_done = false
	_audit_passed = false
	visible = true
	_play_music_cue("terminal", 0.9)
	_enter_phase(Phase.INTRO)


func hide_terminal() -> void:
	_phase = Phase.HIDDEN
	visible = false


func _play_music_cue(cue_id: String, fade_sec: float = -1.0) -> void:
	var music := get_tree().root.get_node_or_null("MusicManager") if get_tree() != null else null
	if music != null and music.has_method("play_cue"):
		music.play_cue(cue_id, fade_sec)


func _enter_phase(phase: int) -> void:
	_phase = phase
	_clear_option_buttons()
	_options_box.visible = false
	_captcha_box.visible = false
	_captcha_close_btn.visible = false
	_log_section.visible = false
	_log_history.visible = false
	_body_label.visible = true
	_primary_btn.visible = true
	_reset_body_layout()
	HudTheme.apply_terminal_title(_title_label)
	HudTheme.apply_terminal_log_label(_body_label)
	_body_label.custom_minimum_size = Vector2(720, 96)
	if is_instance_valid(_prompt_header_label):
		_prompt_header_label.visible = true
	match phase:
		Phase.INTRO:
			_title_label.text = "通信终端 · 接入"
			_set_terminal_body(RunEndingDefs.TERMINAL_INTRO_TEXT)
			_primary_btn.text = "继续"
		Phase.UPLOAD:
			_title_label.text = "通信终端 · 日志上传"
			_header_label.visible = false
			_body_label.text = HudTheme.format_terminal_log(
				"正在将本局勘探日记同步至昆仑中继……\n上传完成后，前代勘探者的记录将与此处合并存档。"
			)
			_primary_btn.text = "开始上传"
		Phase.READ:
			_title_label.text = "通信终端 · 勘探日志"
			_header_label.visible = false
			_body_label.text = "> 已上传本局日记。下方为终端存档（含前代上传与本局记录）。"
			_log_section.visible = true
			_log_history.visible = true
			_refresh_log_history()
			_primary_btn.text = "继续汇报"
		Phase.REPORT:
			_title_label.text = "通信终端 · 勘探汇报"
			_header_label.visible = false
			_body_label.text = "> %s" % RunEndingDefs.TERMINAL_REPORT_PROMPT
			_options_box.visible = true
			_primary_btn.visible = false
			_build_report_options()
		Phase.CAPTCHA:
			_title_label.text = "通信终端 · 身份识别"
			_header_label.visible = false
			_body_label.text = "> %s" % RunEndingDefs.TERMINAL_CAPTCHA_PROMPT
			_body_label.custom_minimum_size = Vector2(720, 0)   # 验证页正文压扁，给拼图/滑块/按钮让位
			_captcha_box.visible = true
			_captcha_close_btn.visible = true
			_setup_puzzle()
			_refresh_captcha_truth_hint()
			_refresh_captcha_close_btn()
			_primary_btn.text = "提交验证"
			_primary_btn.disabled = true
		Phase.EVIDENCE_AUDIT:
			_title_label.text = "通信终端 · 证据审计"
			_header_label.visible = false
			var audit := _evidence_audit_report()
			_audit_passed = bool(audit.get("passed", false))
			_body_label.text = str(audit.get("text", ""))
			_primary_btn.text = "提交证据包" if _audit_passed else "提交中断记录"
			_primary_btn.disabled = false
		Phase.RESULT_FAIL:
			_title_label.text = "通信终端 · 验证失败"
			_title_label.add_theme_font_size_override("font_size", 30)
			_title_label.add_theme_color_override("font_color", COLOR_ALERT)
			if is_instance_valid(_prompt_header_label):
				_prompt_header_label.visible = false
			_apply_centered_body_layout(COLOR_ALERT, 18)
			_body_label.text = "%s\n\n%s" % [
				HudTheme.format_terminal_log(RunEndingDefs.TERMINAL_VERIFY_FAIL_TEXT, false),
				RunEndingDefs.TERMINAL_STRIKE_TEXT,
			]
			_primary_btn.text = "接受结算"
			_primary_btn.disabled = false
		Phase.RESULT_PASS:
			_title_label.text = "通信终端 · 权限移交"
			HudTheme.apply_terminal_title(_title_label)
			_title_label.add_theme_font_size_override("font_size", 28)
			if is_instance_valid(_prompt_header_label):
				_prompt_header_label.visible = false
			_apply_centered_body_layout(Color("#8ec8e8"), 17)
			_body_label.text = "%s\n\n%s" % [
				HudTheme.format_terminal_log(_pass_text(), false),
				HudTheme.format_terminal_log(RunEndingDefs.TERMINAL_TRANSFER_TEXT, false),
			]
			_primary_btn.text = "接管控制台"
			_primary_btn.disabled = false
	call_deferred("_refresh_hover_under_cursor")


## 换阶段时按钮会显隐、启用/禁用、换位置；鼠标不动时 Godot 不会重新计算悬停，
## 这里主动刷新一次，让光标下的按钮立刻进入悬停态、一次点击即可生效。
func _refresh_hover_under_cursor() -> void:
	if not is_inside_tree():
		return
	var viewport := get_viewport()
	if viewport != null:
		viewport.update_mouse_cursor_state()


func _reset_body_layout() -> void:
	_body_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
	_body_label.vertical_alignment = VERTICAL_ALIGNMENT_TOP
	_body_label.remove_theme_font_size_override("font_size")
	_body_label.remove_theme_color_override("font_color")


func _apply_centered_body_layout(color: Color, font_size: int) -> void:
	_body_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_body_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_body_label.add_theme_font_size_override("font_size", font_size)
	_body_label.add_theme_color_override("font_color", color)
	_body_label.custom_minimum_size = Vector2(720, 280)


func _set_terminal_body(raw: String) -> void:
	var header := HudTheme.extract_terminal_header(raw)
	_header_label.text = header
	_header_label.visible = not header.is_empty()
	_body_label.text = HudTheme.format_terminal_log(raw)


func _refresh_log_history() -> void:
	if not is_instance_valid(_log_history):
		return
	_sync_run_truth_to_meta()
	var intel := "> 关键情报：%d / %d" % [
		MetaManager.encounters_unlocked_count(),
		MetaManager.required_encounter_count(),
	]
	if MetaManager.has_all_truth_encounters():
		intel += "\n> 四条指定关键情报已集齐，隐藏结局已解锁。"
	_log_history.text = "%s\n\n%s\n\n%s" % [
		intel,
		MetaManager.format_current_run_preview(_run_journal_entries, 8),
		MetaManager.format_uploaded_logs_preview(4),
	]


func _perform_upload() -> void:
	if _upload_done:
		return
	if not MetaManager.upload_run_journal(_run_journal_entries, _run_layer, _day_index):
		_body_label.text = HudTheme.format_terminal_log(
			"> 本局未记录任何遭遇日记，终端未生成新的上传批次。"
		)
	else:
		MetaManager.save_meta()
	_upload_done = true
	_sync_run_truth_to_meta()


func _build_report_options() -> void:
	for key in RunEndingDefs.TERMINAL_REPORT_OPTIONS.keys():
		var label: String = RunEndingDefs.TERMINAL_REPORT_OPTIONS[key]
		var btn := Button.new()
		btn.text = label
		btn.custom_minimum_size = Vector2(0, 42)
		HudTheme.apply_sci_fi_terminal_button(btn, Color("#8ec8e8"))
		btn.pressed.connect(_on_report_chosen.bind(str(key)))
		_options_box.add_child(btn)
		_option_buttons.append(btn)


func _clear_option_buttons() -> void:
	for btn in _option_buttons:
		if is_instance_valid(btn):
			btn.queue_free()
	_option_buttons.clear()


func _make_section_label(text: String) -> Label:
	var label := Label.new()
	label.text = text
	HudTheme.apply_terminal_section(label)
	return label


func _apply_captcha_slider_theme() -> void:
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(0.06, 0.10, 0.14, 0.88)
	bg.set_corner_radius_all(4)
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color("#3a8ab0")
	fill.set_corner_radius_all(4)
	var grabber := StyleBoxFlat.new()
	grabber.bg_color = Color("#6eb8ff")
	grabber.set_corner_radius_all(3)
	grabber.content_margin_top = 4
	grabber.content_margin_bottom = 4
	_captcha_slider.add_theme_stylebox_override("slider", bg)
	_captcha_slider.add_theme_stylebox_override("grabber_area", fill)
	_captcha_slider.add_theme_stylebox_override("grabber_area_highlight", fill)
	_captcha_slider.add_theme_stylebox_override("grabber", grabber)
	_captcha_slider.add_theme_stylebox_override("grabber_highlight", grabber)


func _on_report_chosen(choice_id: String) -> void:
	_report_choice = choice_id
	_sync_run_truth_to_meta()
	_enter_phase(Phase.CAPTCHA)


func _on_captcha_value_changed(value: float) -> void:
	# 滑块 0..100 → 方形拼块在 [0, PUZZLE_W - 边长] 内左右移动（Y 固定）
	var travel := PUZZLE_W - PUZZLE_PIECE
	var px := (value / 100.0) * travel
	if is_instance_valid(_puzzle_piece):
		_puzzle_piece.position = Vector2(px, PUZZLE_PIECE_Y)
	_puzzle_solved = absf(px - _puzzle_target_x) <= PUZZLE_TOL
	if _puzzle_solved:
		if _terminal_truth_complete():
			_captcha_hint.text = "✓ 图像已对齐；常规提交将被击毙，请点右上角 × 转入证据审计"
		else:
			_captcha_hint.text = "✓ 图像已对齐，可提交验证；或点 × 转入证据审计"
		_captcha_hint.add_theme_color_override("font_color", Color("#6ed08b"))
		if is_instance_valid(_puzzle_piece):
			_puzzle_piece.position = Vector2(_puzzle_target_x, PUZZLE_PIECE_Y)   # 吸附到位
	else:
		if _terminal_truth_complete():
			_captcha_hint.text = "关键情报已集齐：点右上角 × 转入证据审计，方可移交权限。"
			_captcha_hint.add_theme_color_override("font_color", Color("#6ed08b"))
		else:
			_captcha_hint.text = "拖动滑块，将缺失的图块对齐到暗格；也可点右上角 × 转入证据审计"
			_captcha_hint.remove_theme_color_override("font_color")
	_primary_btn.disabled = not _puzzle_solved


## 进入验证时随机一个缺口位置，并把拼块切成对应方块。
func _setup_puzzle() -> void:
	_puzzle_solved = false
	var travel := PUZZLE_W - PUZZLE_PIECE
	# 目标落在中后段，避免一开始(0)就对齐
	_puzzle_target_x = randf_range(travel * 0.45, travel * 0.92)
	if is_instance_valid(_puzzle_gap):
		_puzzle_gap.position = Vector2(_puzzle_target_x, PUZZLE_PIECE_Y)
	var tex := load(PUZZLE_IMG) as Texture2D
	if tex != null and is_instance_valid(_puzzle_piece):
		# 拼块显示的内容 = 完整图中"缺口所在方块"对应的源图区域
		var src_size := tex.get_size()
		var sx := src_size.x / PUZZLE_W
		var sy := src_size.y / PUZZLE_H
		var atlas := AtlasTexture.new()
		atlas.atlas = tex
		atlas.region = Rect2(
			_puzzle_target_x * sx, PUZZLE_PIECE_Y * sy,
			PUZZLE_PIECE * sx, PUZZLE_PIECE * sy
		)
		_puzzle_piece.texture = atlas
		_puzzle_piece.position = Vector2(0.0, PUZZLE_PIECE_Y)
	if is_instance_valid(_captcha_slider):
		_captcha_slider.value = 0.0
	_captcha_hint.text = "拖动滑块，将缺失的图块对齐到暗格；也可点右上角 × 转入证据审计"
	_captcha_hint.remove_theme_color_override("font_color")


func _on_captcha_close_pressed() -> void:
	if _phase != Phase.CAPTCHA:
		return
	_enter_phase(Phase.EVIDENCE_AUDIT)


func _sync_run_truth_to_meta() -> void:
	for entry_var in _run_journal_entries:
		if typeof(entry_var) != TYPE_DICTIONARY:
			continue
		var encounter_id := str((entry_var as Dictionary).get("encounter_id", ""))
		if encounter_id != "":
			MetaManager.unlock_encounter(encounter_id)


func _terminal_truth_complete() -> bool:
	_sync_run_truth_to_meta()
	return MetaManager.has_all_truth_encounters()


func _required_truth_encounter_ids() -> Array[String]:
	return JournalData.required_encounter_ids()


func _run_has_truth_encounter(encounter_id: String) -> bool:
	for entry_var in _run_journal_entries:
		if typeof(entry_var) != TYPE_DICTIONARY:
			continue
		if str((entry_var as Dictionary).get("encounter_id", "")) == encounter_id:
			return true
	return false


func _has_truth_encounter(encounter_id: String) -> bool:
	return MetaManager.has_encounter_unlocked(encounter_id) or _run_has_truth_encounter(encounter_id)


func _truth_audit_label(encounter_id: String) -> String:
	var title := JournalData.title_of(encounter_id)
	if MetaManager.has_encounter_unlocked(encounter_id):
		return "%s（昆仑归档）" % title
	return title


func _truth_audit_passes() -> bool:
	return _terminal_truth_complete()


func _refresh_captcha_truth_hint() -> void:
	if not _terminal_truth_complete():
		return
	_captcha_hint.text = "关键情报已集齐：点右上角 × 转入证据审计，方可移交权限。"
	_captcha_hint.add_theme_color_override("font_color", Color("#6ed08b"))


func _refresh_captcha_close_btn() -> void:
	if not is_instance_valid(_captcha_close_btn):
		return
	_captcha_close_btn.disabled = false
	_captcha_close_btn.modulate = Color.WHITE
	_captcha_close_btn.tooltip_text = "放弃 CAPTCHA，转入证据审计"


func _evidence_audit_report() -> Dictionary:
	_sync_run_truth_to_meta()
	var missing: Array[String] = []
	var present: Array[String] = []
	for encounter_id in _required_truth_encounter_ids():
		if _has_truth_encounter(encounter_id):
			present.append(_truth_audit_label(encounter_id))
		else:
			missing.append(JournalData.title_of(encounter_id))
	var lines: PackedStringArray = []
	lines.append("> 操作者主动放弃 CAPTCHA。")
	lines.append("> 终端转入异常中断审计，核对关键情报归档与本局勘探日记。")
	lines.append("")
	if MetaManager.has_all_truth_encounters():
		lines.append("> 四条指定关键情报已在昆仑归档中拼合。")
		if not present.is_empty():
			lines.append("> 已归档关键情报：%s" % "、".join(present))
		lines.append("> 关键情报链完整。")
		lines.append("> 操作员 CAPTCHA 已放弃；情报链验证通过，紧急移交后门。")
		return {"passed": true, "text": "\n".join(lines)}
	lines.append("> 缺失关键情报：%s" % "、".join(missing))
	lines.append("> 中断行为缺少授权依据。")
	return {"passed": false, "text": "\n".join(lines)}


func _pass_text() -> String:
	if _audit_passed:
		return RunEndingDefs.TERMINAL_AUDIT_PASS_TEXT
	return RunEndingDefs.TERMINAL_VERIFY_PASS_TEXT


func _on_primary_pressed() -> void:
	match _phase:
		Phase.INTRO:
			_enter_phase(Phase.UPLOAD)
		Phase.UPLOAD:
			_perform_upload()
			_enter_phase(Phase.READ)
		Phase.READ:
			_enter_phase(Phase.REPORT)
		Phase.CAPTCHA:
			if not _puzzle_solved:
				return
			_enter_phase(Phase.RESULT_FAIL)
		Phase.EVIDENCE_AUDIT:
			if _audit_passed:
				_enter_phase(Phase.RESULT_PASS)
			else:
				_enter_phase(Phase.RESULT_FAIL)
		Phase.RESULT_FAIL:
			hide_terminal()
			strike_completed.emit()
		Phase.RESULT_PASS:
			hide_terminal()
			transfer_completed.emit()
