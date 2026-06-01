init python:
    import json
    import re

    ADV_CHAR_RE = re.compile(r"^adv_char_(\d+)_(\d+)$")
    ADV_MAIN_RE = re.compile(r"^adv_main_(\d+)_(\d+)$")
    ADV_EVENT_RE = re.compile(r"^adv_event_(\d+)_(\d+)$")
    CHARACTER_SELECT_PAGE_SIZE = 18
    MAIN_CHAPTER_SELECT_PAGE_SIZE = 30
    MAIN_CHAPTER_SELECT_COLS = 5
    MAIN_CHAPTER_SELECT_ROWS = 7
    MAIN_CHAPTER_SELECT_TILE_WIDTH = 225
    MAIN_CHAPTER_SELECT_TILE_HEIGHT = 80
    EVENT_SELECT_PAGE_SIZE = 20
    EVENT_SELECT_COLS = 4
    EVENT_SELECT_ROWS = 7
    EVENT_SELECT_TILE_WIDTH = 305
    EVENT_SELECT_TILE_HEIGHT = 100
    CHARACTER_SELECT_COLS = 3
    CHARACTER_SELECT_ROWS = 6
    CHARACTER_SELECT_TILE_WIDTH = 450
    CHARACTER_SELECT_TILE_HEIGHT = 106
    CHARACTER_SELECT_GRID_SPACING = 8
    SCENARIO_EVENT_PREVIEW_INDICES = (4, 5)
    SCENARIO_SELECT_NAV_WIDTH = 180
    SCENARIO_LIST_WIDTH = 430
    SCENARIO_EVENT_PREVIEW_WIDTH = 360
    SCENARIO_EVENT_PREVIEW_HEIGHT = 202
    MENU_MANIFEST_PATH = "metadata/menu_manifest.json"

    scenario_map = {}
    main_story_map = {}
    event_story_map = {}
    event_title_map = {}
    event_icon_map = {}
    char_name_map = {}
    char_image_map = {}
    char_fullbody_map = {}
    char_halfbody_map = {}
    scenario_event_image_map = {}
    menu_manifest = {}
    menu_manifest_loaded = False

    def _load_json_file(path):
        f = renpy.file(path)
        try:
            raw = f.read()
        finally:
            f.close()
        if not isinstance(raw, str):
            raw = raw.decode("utf-8")
        return json.loads(raw)

    def _image_file_loadable(image_path):
        return renpy.loadable("images/{}".format(image_path))

    def _load_menu_manifest():
        generated_manifest = globals().get("generated_menu_manifest")
        if isinstance(generated_manifest, dict):
            return generated_manifest
        try:
            return _load_json_file(MENU_MANIFEST_PATH)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            renpy.log("Unable to load menu manifest {}: {}".format(MENU_MANIFEST_PATH, exc))
            return {}

    def _load_int_list_map(value):
        result = {}
        if not isinstance(value, dict):
            return result
        for key, raw_values in value.items():
            try:
                int_key = int(key)
            except (TypeError, ValueError):
                continue
            values = []
            if isinstance(raw_values, list):
                for raw_value in raw_values:
                    try:
                        values.append(int(raw_value))
                    except (TypeError, ValueError):
                        pass
            if values:
                result[int_key] = sorted(set(values))
        return result

    def _ensure_menu_manifest_loaded():
        global scenario_map
        global main_story_map
        global event_story_map
        global event_title_map
        global event_icon_map
        global char_name_map
        global char_image_map
        global char_fullbody_map
        global char_halfbody_map
        global scenario_event_image_map
        global character_ids
        global main_chapter_ids
        global event_ids
        global menu_manifest
        global menu_manifest_loaded

        if menu_manifest_loaded:
            return

        menu_manifest = _load_menu_manifest()
        scenario_map = _load_int_list_map(menu_manifest.get("character_scenarios", {}))
        main_story_map = _load_int_list_map(menu_manifest.get("main_story", {}))
        event_story_map = _load_int_list_map(menu_manifest.get("event_story", {}))

        character_ids = sorted(scenario_map.keys())
        main_chapter_ids = sorted(main_story_map.keys())
        event_ids = sorted(event_story_map.keys())

        event_title_map = {}
        event_icon_map = {}
        char_name_map = {}
        char_image_map = {}
        char_fullbody_map = {}
        char_halfbody_map = {}
        scenario_event_image_map = {}

        for c in menu_manifest.get("characters", []):
            try:
                cid = int(c["id"])
            except (KeyError, TypeError, ValueError):
                continue

            name = c.get("name")
            if name:
                char_name_map[cid] = name

            image = c.get("image")
            if image and _image_file_loadable(image):
                char_image_map[cid] = image

            fullbody_images = [
                image_path
                for image_path in c.get("fullbody_images", [])
                if _image_file_loadable(image_path)
            ]
            if fullbody_images:
                char_fullbody_map[cid] = fullbody_images

            halfbody_groups = []
            for group in c.get("halfbody_groups", []):
                if not group or len(group) != 2:
                    continue
                first_image, variant_images = group
                variant_images = [
                    image_path
                    for image_path in variant_images
                    if _image_file_loadable(image_path)
                ]
                if first_image in variant_images:
                    halfbody_groups.append((first_image, variant_images))
            if halfbody_groups:
                char_halfbody_map[cid] = halfbody_groups

        for cid_text, scenario_images in menu_manifest.get("scenario_event_images", {}).items():
            try:
                cid = int(cid_text)
            except (TypeError, ValueError):
                continue
            for idx_text, event_images in scenario_images.items():
                try:
                    idx = int(idx_text)
                except (TypeError, ValueError):
                    continue
                loadable_images = [
                    image_path
                    for image_path in event_images
                    if _image_file_loadable(image_path)
                ]
                if loadable_images:
                    scenario_event_image_map.setdefault(cid, {})[idx] = loadable_images

        for ev in menu_manifest.get("events", []):
            try:
                eid = int(ev["id"])
            except (KeyError, TypeError, ValueError):
                continue
            title = ev.get("title")
            if title:
                event_title_map[eid] = title
            icon = ev.get("icon")
            if icon and _image_file_loadable(icon):
                event_icon_map[eid] = icon

        if not char_name_map:
            char_name_map = {
                cid: "Character {}".format(cid)
                for cid in character_ids
            }

        menu_manifest_loaded = True

    def _translate_char_display_name(name):
        return " / ".join(_(part) for part in name.split(" / "))

    def get_char_name(cid):
        _ensure_menu_manifest_loaded()
        return _translate_char_display_name(char_name_map.get(cid, "Character {}".format(cid)))

    def get_char_image(cid):
        _ensure_menu_manifest_loaded()
        return char_image_map.get(cid)

    def get_char_fullbody_images(cid):
        _ensure_menu_manifest_loaded()
        return char_fullbody_map.get(cid, [])

    def get_char_halfbody_images(cid):
        _ensure_menu_manifest_loaded()
        return char_halfbody_map.get(cid, [])

    def get_scenario_event_images(cid, idx):
        _ensure_menu_manifest_loaded()
        return scenario_event_image_map.get(cid, {}).get(idx, [])

    def get_scenarios(cid):
        _ensure_menu_manifest_loaded()
        return scenario_map.get(cid, [])

    def get_favourite_character_ids():
        if not hasattr(persistent, "favourite_character_ids") or persistent.favourite_character_ids is None:
            persistent.favourite_character_ids = []

        result = []
        seen = set()
        changed = False

        for cid in persistent.favourite_character_ids:
            try:
                cid = int(cid)
            except (TypeError, ValueError):
                changed = True
                continue

            if cid in seen:
                changed = True
                continue

            seen.add(cid)
            result.append(cid)

        if changed or result != persistent.favourite_character_ids:
            persistent.favourite_character_ids = result

        return result

    def is_character_favourite(cid):
        return int(cid) in set(get_favourite_character_ids())

    def toggle_character_favourite(cid):
        cid = int(cid)
        favourites = get_favourite_character_ids()
        if cid in favourites:
            favourites = [
                fav_cid for fav_cid in favourites
                if fav_cid != cid
            ]
        else:
            favourites = favourites + [cid]

        persistent.favourite_character_ids = favourites
        renpy.save_persistent()
        renpy.restart_interaction()

    def get_selectable_character_ids(favourites_only=False):
        _ensure_menu_manifest_loaded()
        selectable = [
            cid for cid in character_ids
        ]
        if favourites_only:
            favourites = set(get_favourite_character_ids())
            selectable = [
                cid for cid in selectable
                if cid in favourites
            ]
        return selectable

    def get_character_select_page_count(favourites_only=False):
        selectable_count = len(get_selectable_character_ids(favourites_only))
        return max(1, (selectable_count + CHARACTER_SELECT_PAGE_SIZE - 1) // CHARACTER_SELECT_PAGE_SIZE)

    def clamp_character_select_page(page, favourites_only=False):
        page_count = get_character_select_page_count(favourites_only)
        return min(max(int(page), 0), page_count - 1)

    def get_character_select_page_ids(page, favourites_only=False):
        page = clamp_character_select_page(page, favourites_only)
        start = page * CHARACTER_SELECT_PAGE_SIZE
        return get_selectable_character_ids(favourites_only)[start:start + CHARACTER_SELECT_PAGE_SIZE]

    def get_main_chapters():
        _ensure_menu_manifest_loaded()
        return main_chapter_ids

    def get_main_episodes(chapter_id):
        _ensure_menu_manifest_loaded()
        return main_story_map.get(chapter_id, [])

    def get_main_chapter_select_page_count():
        _ensure_menu_manifest_loaded()
        chapter_count = len(main_chapter_ids)
        return max(1, (chapter_count + MAIN_CHAPTER_SELECT_PAGE_SIZE - 1) // MAIN_CHAPTER_SELECT_PAGE_SIZE)

    def clamp_main_chapter_select_page(page):
        page_count = get_main_chapter_select_page_count()
        return min(max(int(page), 0), page_count - 1)

    def get_main_chapter_select_page_ids(page):
        page = clamp_main_chapter_select_page(page)
        start = page * MAIN_CHAPTER_SELECT_PAGE_SIZE
        return main_chapter_ids[start:start + MAIN_CHAPTER_SELECT_PAGE_SIZE]

    def get_events():
        _ensure_menu_manifest_loaded()
        return event_ids

    def get_event_episodes(event_id):
        _ensure_menu_manifest_loaded()
        return event_story_map.get(event_id, [])

    def get_event_title(event_id):
        _ensure_menu_manifest_loaded()
        return event_title_map.get(event_id, "")

    def get_event_icon(event_id):
        _ensure_menu_manifest_loaded()
        return event_icon_map.get(event_id)

    def get_event_select_page_count():
        _ensure_menu_manifest_loaded()
        count = len(event_ids)
        return max(1, (count + EVENT_SELECT_PAGE_SIZE - 1) // EVENT_SELECT_PAGE_SIZE)

    def clamp_event_select_page(page):
        count = get_event_select_page_count()
        return min(max(int(page), 0), count - 1)

    def get_event_select_page_ids(page):
        page = clamp_event_select_page(page)
        start = page * EVENT_SELECT_PAGE_SIZE
        return event_ids[start:start + EVENT_SELECT_PAGE_SIZE]


default character_select_page = 0
default character_select_favourites_only = False
default character_select_favourites_page = 0
default main_chapter_select_page = 0
default event_story_select_page = 0


screen character_select():
    modal True
    zorder 150

    $ page_variable = "character_select_favourites_page" if character_select_favourites_only else "character_select_page"
    $ raw_page = character_select_favourites_page if character_select_favourites_only else character_select_page
    $ page = clamp_character_select_page(raw_page, character_select_favourites_only)
    $ page_count = get_character_select_page_count(character_select_favourites_only)
    $ page_ids = get_character_select_page_ids(page, character_select_favourites_only)

    key "game_menu" action Return(None)

    add gui.main_menu_background

    frame:
        style "game_menu_outer_frame"

        hbox:
            frame:
                style "game_menu_navigation_frame"

            frame:
                style "game_menu_content_frame"

                vbox:
                    spacing 10
                    xalign 0.5

                    hbox:
                        spacing 16
                        xalign 0.5

                        textbutton _("All Characters"):
                            ysize 48
                            selected not character_select_favourites_only
                            action SetVariable("character_select_favourites_only", False)

                        textbutton _("Favourites Only"):
                            ysize 48
                            selected character_select_favourites_only
                            action SetVariable("character_select_favourites_only", True)

                    grid CHARACTER_SELECT_COLS CHARACTER_SELECT_ROWS:
                        spacing CHARACTER_SELECT_GRID_SPACING

                        for cid in page_ids:
                            $ char_image = get_char_image(cid)
                            $ favourite_selected = is_character_favourite(cid)
                            $ favourite_label = _("Favourited") if favourite_selected else _("Favourite")
                            fixed:
                                xysize (CHARACTER_SELECT_TILE_WIDTH, CHARACTER_SELECT_TILE_HEIGHT)

                                button:
                                    xysize (CHARACTER_SELECT_TILE_WIDTH, CHARACTER_SELECT_TILE_HEIGHT)
                                    background "#00000033"
                                    hover_background "#ffffff22"
                                    selected_background "#ffffff33"
                                    action Return(cid)
                                    tooltip get_char_name(cid)

                                    if char_image:
                                        add char_image:
                                            xysize (CHARACTER_SELECT_TILE_WIDTH, CHARACTER_SELECT_TILE_HEIGHT)
                                            fit "contain"
                                    else:
                                        text get_char_name(cid):
                                            xalign 0.5
                                            yalign 0.5
                                            color "#ffffff"
                                            hover_color gui.hover_color

                                textbutton favourite_label:
                                    xysize (150, 36)
                                    xalign 1.0
                                    yalign 0.0
                                    selected favourite_selected
                                    action Function(toggle_character_favourite, cid)

                        for _i in range(CHARACTER_SELECT_PAGE_SIZE - len(page_ids)):
                            null width CHARACTER_SELECT_TILE_WIDTH height CHARACTER_SELECT_TILE_HEIGHT

                    hbox:
                        spacing 24
                        xalign 0.5

                        textbutton _("Previous"):
                            ysize 48
                            sensitive page > 0
                            action SetVariable(page_variable, page - 1)

                        text _("Page {} / {}".format(page + 1, page_count)):
                            yalign 0.5
                            color "#ffffff"

                        textbutton _("Next"):
                            ysize 48
                            sensitive page + 1 < page_count
                            action SetVariable(page_variable, page + 1)

    label _("Select Character"):
        style "game_menu_label"

    textbutton _("Main Menu"):
        style "return_button"
        action Return(None)


screen scenario_select(char_id):
    modal True
    zorder 150

    key "game_menu" action Return(None)

    $ char_name = get_char_name(char_id)
    $ scenarios = get_scenarios(char_id)
    $ fullbody_images = get_char_fullbody_images(char_id)
    $ halfbody_groups = get_char_halfbody_images(char_id)

    add Solid("#020303")

    frame:
        style "game_menu_outer_frame"
        background None

        hbox:
            frame:
                xsize SCENARIO_SELECT_NAV_WIDTH
                yfill True
                background None

            frame:
                style "game_menu_content_frame"

                hbox:
                    spacing 36

                    viewport:
                        xsize SCENARIO_LIST_WIDTH
                        scrollbars None
                        mousewheel True
                        draggable True
                        pagekeys True
                        side_yfill True

                        vbox:
                            spacing 10

                            for idx in scenarios:
                                textbutton "Scenario {}".format(idx):
                                    action Return(idx)
                                    xfill True

                                $ event_images = get_scenario_event_images(char_id, idx)
                                if idx in SCENARIO_EVENT_PREVIEW_INDICES and event_images:
                                    button:
                                        xysize (SCENARIO_EVENT_PREVIEW_WIDTH, SCENARIO_EVENT_PREVIEW_HEIGHT)
                                        background "#00000033"
                                        hover_background "#ffffff22"
                                        action Show("event_cg_viewer", event_images=event_images)
                                        tooltip _("Event CG")

                                        add event_images[0]:
                                            xysize (SCENARIO_EVENT_PREVIEW_WIDTH, SCENARIO_EVENT_PREVIEW_HEIGHT)
                                            fit "contain"

                                        text _("Press Image for CG View"):
                                            xalign 0.5
                                            yalign 1.0
                                            size 14
                                            color "#ffffff"
                                            outlines [(2, "#000000cc", 0, 0)]

                    fixed:
                        xfill True
                        yfill True

                        if fullbody_images or halfbody_groups:
                            text _("Gallery"):
                                xpos 0.5
                                xanchor 0.5
                                ypos -50
                                size 36
                                color "#ffffff"

                            vpgrid:
                                cols 3
                                spacing 18
                                xalign 0.5
                                ypos 20
                                scrollbars "vertical"
                                mousewheel True
                                draggable True
                                pagekeys True
                                side_yfill True

                                for stand_image in fullbody_images:
                                    button:
                                        xysize (310, 190)
                                        background "#00000000"
                                        hover_background "#ffffff22"
                                        action Show("stand_cg_viewer", stand_image=stand_image)

                                        add stand_image:
                                            xysize (310, 190)
                                            fit "contain"

                                for first_image, variant_images in halfbody_groups:
                                    button:
                                        xysize (310, 190)
                                        background "#00000000"
                                        hover_background "#ffffff22"
                                        action Show("event_cg_viewer", event_images=variant_images)

                                        add first_image:
                                            xysize (310, 190)
                                            fit "contain"

    label _("Scenarios: {}".format(char_name)):
        style "game_menu_label"

    textbutton _("Back"):
        style "return_button"
        action Return(None)


screen stand_cg_viewer(stand_image):
    modal True
    zorder 250

    key "game_menu" action Hide("stand_cg_viewer")
    key "dismiss" action Hide("stand_cg_viewer")

    button:
        xfill True
        yfill True
        background "#000000e6"
        hover_background "#000000e6"
        action Hide("stand_cg_viewer")

        add stand_image:
            xysize (1920, 1080)
            fit "contain"
            xalign 0.5
            yalign 0.5


screen event_cg_viewer(event_images, image_index=0):
    modal True
    zorder 250

    $ visible_index = min(max(image_index, 0), len(event_images) - 1)
    $ next_action = Show("event_cg_viewer", event_images=event_images, image_index=visible_index + 1) if visible_index + 1 < len(event_images) else Hide("event_cg_viewer")

    key "game_menu" action Hide("event_cg_viewer")
    key "dismiss" action Hide("event_cg_viewer")

    button:
        xfill True
        yfill True
        background "#000000e6"
        hover_background "#000000e6"
        action next_action

        add event_images[visible_index]:
            xysize (1920, 1080)
            fit "contain"
            xalign 0.5
            yalign 0.5


screen main_story_select():
    modal True
    zorder 150

    $ page = clamp_main_chapter_select_page(main_chapter_select_page)
    $ page_count = get_main_chapter_select_page_count()
    $ page_ids = get_main_chapter_select_page_ids(page)

    key "game_menu" action Return(None)

    add gui.main_menu_background

    frame:
        style "game_menu_outer_frame"

        hbox:
            frame:
                style "game_menu_navigation_frame"

            frame:
                style "game_menu_content_frame"

                vbox:
                    spacing 10
                    xalign 0.5

                    grid MAIN_CHAPTER_SELECT_COLS MAIN_CHAPTER_SELECT_ROWS:
                        spacing 8

                        for chapter_id in page_ids:
                            $ episodes = get_main_episodes(chapter_id)
                            button:
                                xysize (MAIN_CHAPTER_SELECT_TILE_WIDTH, MAIN_CHAPTER_SELECT_TILE_HEIGHT)
                                background "#00000033"
                                hover_background "#ffffff22"
                                selected_background "#ffffff33"
                                action Return(chapter_id)

                                text _("Chapter {}".format(chapter_id)):
                                    xalign 0.5
                                    yalign 0.5
                                    color "#ffffff"
                                    hover_color gui.hover_color

                        for _i in range(MAIN_CHAPTER_SELECT_PAGE_SIZE - len(page_ids)):
                            null width MAIN_CHAPTER_SELECT_TILE_WIDTH height MAIN_CHAPTER_SELECT_TILE_HEIGHT

                    hbox:
                        spacing 24
                        xalign 0.5

                        textbutton _("Previous"):
                            ysize 48
                            sensitive page > 0
                            action SetVariable("main_chapter_select_page", page - 1)

                        text _("Page {} / {}".format(page + 1, page_count)):
                            yalign 0.5
                            color "#ffffff"

                        textbutton _("Next"):
                            ysize 48
                            sensitive page + 1 < page_count
                            action SetVariable("main_chapter_select_page", page + 1)

    label _("Main Story"):
        style "game_menu_label"

    textbutton _("Main Menu"):
        style "return_button"
        action Return(None)


screen main_story_episode_select(chapter_id):
    modal True
    zorder 150

    key "game_menu" action Return(None)

    $ episodes = get_main_episodes(chapter_id)

    add Solid("#020303")

    frame:
        style "game_menu_outer_frame"
        background None

        hbox:
            frame:
                xsize SCENARIO_SELECT_NAV_WIDTH
                yfill True
                background None

            frame:
                style "game_menu_content_frame"

                viewport:
                    scrollbars None
                    mousewheel True
                    draggable True
                    pagekeys True
                    side_yfill True

                    vbox:
                        spacing 10

                        for episode_id in episodes:
                            textbutton _("Episode {}".format(episode_id)):
                                action Return(episode_id)
                                xfill True

    label _("Chapter {} - Episodes".format(chapter_id)):
        style "game_menu_label"

    textbutton _("Back"):
        style "return_button"
        action Return(None)


screen event_story_select():
    modal True
    zorder 150

    $ page = clamp_event_select_page(event_story_select_page)
    $ page_count = get_event_select_page_count()
    $ page_ids = get_event_select_page_ids(page)

    key "game_menu" action Return(None)

    add gui.main_menu_background

    frame:
        style "game_menu_outer_frame"

        hbox:
            frame:
                style "game_menu_navigation_frame"

            frame:
                style "game_menu_content_frame"

                vbox:
                    spacing 10
                    xalign 0.5

                    grid EVENT_SELECT_COLS EVENT_SELECT_ROWS:
                        spacing 8

                        for event_id in page_ids:
                            $ event_icon = get_event_icon(event_id)
                            $ event_title = get_event_title(event_id)
                            $ event_tooltip = event_title if event_title else "Event {}".format(event_id)
                            button:
                                xysize (EVENT_SELECT_TILE_WIDTH, EVENT_SELECT_TILE_HEIGHT)
                                background "#00000033"
                                hover_background "#ffffff22"
                                selected_background "#ffffff33"
                                action Return(event_id)
                                tooltip event_tooltip

                                if event_icon:
                                    add event_icon:
                                        xysize (EVENT_SELECT_TILE_WIDTH, EVENT_SELECT_TILE_HEIGHT)
                                        fit "contain"
                                else:
                                    text _("Event {}".format(event_id)):
                                        xalign 0.5
                                        yalign 0.5
                                        color "#ffffff"
                                        hover_color gui.hover_color

                        for _i in range(EVENT_SELECT_PAGE_SIZE - len(page_ids)):
                            null width EVENT_SELECT_TILE_WIDTH height EVENT_SELECT_TILE_HEIGHT

                    hbox:
                        spacing 24
                        xalign 0.5

                        textbutton _("Previous"):
                            ysize 48
                            sensitive page > 0
                            action SetVariable("event_story_select_page", page - 1)

                        text _("Page {} / {}".format(page + 1, page_count)):
                            yalign 0.5
                            color "#ffffff"

                        textbutton _("Next"):
                            ysize 48
                            sensitive page + 1 < page_count
                            action SetVariable("event_story_select_page", page + 1)

    label _("Event Stories"):
        style "game_menu_label"

    textbutton _("Main Menu"):
        style "return_button"
        action Return(None)


screen event_story_episode_select(event_id):
    modal True
    zorder 150

    key "game_menu" action Return(None)

    $ episodes = get_event_episodes(event_id)
    $ event_title = get_event_title(event_id)
    $ header_text = "Event {}".format(event_id)

    add Solid("#020303")

    frame:
        style "game_menu_outer_frame"
        background None

        hbox:
            frame:
                xsize SCENARIO_SELECT_NAV_WIDTH
                yfill True
                background None

            frame:
                style "game_menu_content_frame"

                vbox:
                    if event_title:
                        text event_title:
                            xalign 0.5
                            size 28
                            color "#ffffff"
                            outlines [(2, "#000000cc", 0, 0)]
                            ypos 10

                    viewport:
                        scrollbars None
                        mousewheel True
                        draggable True
                        pagekeys True
                        side_yfill True

                        vbox:
                            spacing 10

                            if event_title:
                                null height 40

                            for episode_id in episodes:
                                textbutton _("Episode {}".format(episode_id)):
                                    action Return(episode_id)
                                    xfill True

    label _("{} - Episodes".format(header_text)):
        style "game_menu_label"

    textbutton _("Back"):
        style "return_button"
        action Return(None)
