const { player, state, t } = window.DashHub;

player.register("simple_player.player", {
	read: () => state.value.simple_player,
	// Address of the cover. A player with covers serves them from a route of its plugin.py.
	art: () => "",
	actions: { toggle: "simple_player.toggle", next: "simple_player.next", prev: "simple_player.prev", seek: "simple_player.seek" },
	hint: () => t("simple_player.nothing"),
});
