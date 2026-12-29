extends SceneTree

# Standalone oracle. Run only through python -m ai.tests.parity.
# Do not instantiate main.gd, open a socket, or load/save a player expedition.
func _initialize():
	var args = OS.get_cmdline_user_args()
	var source = GDScript.new()
	source.source_code = FileAccess.get_file_as_string(args[0])
	if source.reload() != OK:
		quit(2)
		return
	var game = source.new()
	var input = FileAccess.open(args[1], FileAccess.READ)
	var output = FileAccess.open(args[2], FileAccess.WRITE)
	while input.get_position() < input.get_length():
		var action = JSON.parse_string(input.get_line())
		var ok = game.act(action)
		output.store_line(JSON.stringify([ok, game.observe()]))
	output.close()
	quit()
