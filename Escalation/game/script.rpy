init python:
    renpy.music.register_channel("loop_sound", mixer="sfx", loop=True)
    config.image_cache_size_mb = 2048
    config.predict_statements = 5
    config.predict_screens = False
    config.fast_skipping = False
    config.skip_sounds = True
    config.rollback_enabled = False
    config.has_autosave = False
    config.has_quicksave = False
    config.keymap["save"] = []
    config.keymap["quick_save"] = []
    config.keymap["quick_load"] = []
    config.keymap["load"] = []
    config.keymap["rollback"] = []
    config.keymap["rollforward"] = []
    config.keymap["fast_skip"] = []

    LAZY_SCENE_ROOT = "metadata/lazy_scenes"
    lazy_scenario_labels = {}

    def esc_pause(seconds):
        if renpy.is_skipping():
            return False
        return renpy.pause(seconds)

    def _lazy_scene_rel_path(scenario_label):
        return scenario_label.replace("_", "/", 2) + ".txt"

    def _lazy_scene_language_key(language):
        if language:
            return str(language)
        return "base"

    def _lazy_scene_runtime_label(language_key, scenario_label):
        safe_language = "".join(
            ch if ch.isalnum() or ch == "_" else "_"
            for ch in language_key
        )
        safe_scenario = "".join(
            ch if ch.isalnum() or ch == "_" else "_"
            for ch in scenario_label
        )
        return "lazy_scene_{}_{}".format(safe_language, safe_scenario)

    def _read_lazy_scene_body(path):
        f = renpy.file(path)
        try:
            raw = f.read()
        finally:
            f.close()
        if not isinstance(raw, str):
            raw = raw.decode("utf-8")
        return raw

    def lazy_scenario_label(scenario_label):
        language = renpy.game.preferences.language
        rel_path = _lazy_scene_rel_path(scenario_label)
        candidates = []
        if language:
            candidates.append((str(language), "{}/{}/{}".format(LAZY_SCENE_ROOT, language, rel_path)))
        candidates.append(("base", "{}/base/{}".format(LAZY_SCENE_ROOT, rel_path)))

        for language_key, path in candidates:
            if not renpy.loadable(path):
                continue

            cache_key = (language_key, scenario_label)
            cached_label = lazy_scenario_labels.get(cache_key)
            if cached_label:
                return cached_label

            runtime_label = _lazy_scene_runtime_label(language_key, scenario_label)
            script = "label {}:\n{}".format(runtime_label, _read_lazy_scene_body(path))
            loaded_label = renpy.load_string(script, filename=path)
            if not loaded_label:
                return None
            lazy_scenario_labels[cache_key] = runtime_label
            return runtime_label

        renpy.log("Lazy scenario body not found: {}".format(scenario_label))
        return None

    def cleanup_scenario_audio():
        renpy.music.stop(channel="voice")
        renpy.music.stop(channel="sound")
        renpy.music.stop(channel="loop_sound")
        renpy.music.stop(channel="music")

    def exit_current_scenario():
        global current_scenario_exit_label

        target = current_scenario_exit_label
        if not target:
            return

        current_scenario_exit_label = None
        renpy.stop_skipping()
        cleanup_scenario_audio()
        renpy.pop_call()
        renpy.jump(target)

default current_scenario_exit_label = None

image black = Solid("#000")

transform fill_screen:
    xysize (config.screen_width, config.screen_height)
    fit "fill"

transform stand_left:
    xpos -405
    zoom 1.5

transform stand_center:
    xpos 0
    zoom 1.5

transform stand_right:
    xpos 555
    zoom 1.5

label start:
    jump character_loop

label character_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ char_id = renpy.call_screen("character_select")
    if type(char_id) is not int:
        return
    jump scenario_loop

label scenario_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ scenario_idx = renpy.call_screen("scenario_select", char_id=char_id)
    if type(scenario_idx) is not int:
        jump character_loop
    $ scenario_label = lazy_scenario_label("adv_char_{}_{}".format(char_id, scenario_idx))
    if scenario_label is None:
        jump scenario_loop
    $ renpy.block_rollback(purge=True)
    $ current_scenario_exit_label = "scenario_loop"
    call expression scenario_label from _call_expression
    $ current_scenario_exit_label = None
    $ cleanup_scenario_audio()
    $ renpy.stop_skipping()
    jump scenario_loop

label main_story_chapter_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ chapter_id = renpy.call_screen("main_story_select")
    if type(chapter_id) is not int:
        return
    jump main_story_episode_loop

label main_story_episode_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ episode_id = renpy.call_screen("main_story_episode_select", chapter_id=chapter_id)
    if type(episode_id) is not int:
        jump main_story_chapter_loop
    $ scenario_label = lazy_scenario_label("adv_main_{}_{}".format(chapter_id, episode_id))
    if scenario_label is None:
        jump main_story_episode_loop
    $ renpy.block_rollback(purge=True)
    $ current_scenario_exit_label = "main_story_episode_loop"
    call expression scenario_label from _call_expression_2
    $ current_scenario_exit_label = None
    $ cleanup_scenario_audio()
    $ renpy.stop_skipping()
    jump main_story_episode_loop

label event_story_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ event_id = renpy.call_screen("event_story_select")
    if type(event_id) is not int:
        return
    jump event_story_episode_loop

label event_story_episode_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ episode_id = renpy.call_screen("event_story_episode_select", event_id=event_id)
    if type(episode_id) is not int:
        jump event_story_loop
    $ scenario_label = lazy_scenario_label("adv_event_{}_{}".format(event_id, episode_id))
    if scenario_label is None:
        jump event_story_episode_loop
    $ renpy.block_rollback(purge=True)
    $ current_scenario_exit_label = "event_story_episode_loop"
    call expression scenario_label from _call_expression_3
    $ current_scenario_exit_label = None
    $ cleanup_scenario_audio()
    $ renpy.stop_skipping()
    jump event_story_episode_loop
