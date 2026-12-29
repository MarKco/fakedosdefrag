#!/usr/bin/env python3
"""Finto Microsoft Defrag (MS-DOS 6.x) - disco casuale a ogni avvio.

Riproduce il layout e i colori della schermata "Optimize" del vero
DEFRAG.EXE: barra nera in alto, griglia blocchi su sfondo blu, riquadri
Status/Legend in basso, barra azione in fondo.
"""

import argparse
import curses
import random
import time

# --- stati dei blocchi (cluster) del finto disco ---
STATE_FREE, STATE_FILE, STATE_UNMOV, STATE_BAD = range(4)

USED_CHAR = '▪'
UNUSED_CHAR = '▒'
UNMOV_CHAR = 'X'
BAD_CHAR = 'B'
READ_CHAR = 'r'
WRITE_CHAR = 'W'

# --- color pair ids ---
P_USED, P_USED_WAVE = 1, 2
P_UNUSED, P_UNUSED_WAVE = 3, 4
P_UNMOV, P_UNMOV_WAVE = 5, 6
P_BAD, P_BAD_WAVE = 7, 8
P_READ = 9
P_WRITE = 10
P_TITLEBAR = 11
P_ACTIONTEXT = 12
P_LABELBAR = 13
P_BODY = 14

# --- pair ids per la skin "Scandisk" (finestra grigia su sfondo blu) ---
P_SD_DIALOG = 15     # testo/bordi: nero su grigio
P_SD_TITLE = 16      # titolo finestra: bianco su grigio
P_SD_UNUSED = 17      # settore libero: cella nera piena
P_SD_SOME_USED = 18   # gruppo misto: puntino nero su ciano scuro/petrolio
P_SD_USED = 19        # gruppo pieno: puntino nero su ciano chiaro
P_SD_BAD = 20         # settore bad: 'B' rosso su nero
P_SD_WAVE = 21        # cella già esaminata: nero su giallo
P_SD_BAD_WAVE = 22    # settore bad già esaminato: rosso su giallo
P_SD_SHADOW = 23      # ombra proiettata dalla finestra grigia sullo sfondo blu

SOLID_CHAR = '█'
DOT_CHAR = '•'

SPEED_LEVELS = [0.125, 0.25, 0.375, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0]
SPEED_DEFAULT_IDX = 5

# livelli di densità (peso relativo nella generazione a chiazze) per i
# blocchi Bad e Unmovable, regolabili a runtime con b/B e x/X
BAD_LEVELS = [0.0, 0.01, 0.02, 0.04, 0.08, 0.15]
BAD_DEFAULT_IDX = 1
UNMOV_LEVELS = [0.0, 0.03, 0.06, 0.10, 0.16, 0.25]
UNMOV_DEFAULT_IDX = 1

TARGET_TOTAL_SECONDS = 7.5 * 60
# sotto queste misure i riquadri non ci stanno: si chiede di allargare la finestra
MIN_HEIGHT, MIN_WIDTH = 16, 40

CLUSTERS_PER_BLOCK_CHOICES = [12, 18, 27, 36, 54, 72]

# molti terminali ridefiniscono i colori ANSI base (es. blu chiaro invece di
# blu navy, giallo che vira all'arancione): se il terminale lo consente,
# ritocchiamo la palette per avvicinarci ai colori reali di DEFRAG.EXE, e la
# ripristiniamo sempre a fine esecuzione.
PALETTE_OVERRIDES = {
    curses.COLOR_BLUE: (0, 0, 680),
    curses.COLOR_WHITE: (1000, 1000, 1000),
    curses.COLOR_YELLOW: (1000, 1000, 0),
    curses.COLOR_RED: (1000, 150, 150),
    curses.COLOR_GREEN: (720, 720, 720),   # riusato come "grigio" per la finestra Scandisk
    curses.COLOR_CYAN: (0, 1000, 1000),    # ciano chiaro/brillante (gruppi "used")
    curses.COLOR_MAGENTA: (0, 620, 580),   # riusato come ciano scuro/petrolio ("some used")
}


def apply_authentic_palette():
    curses.start_color()
    if not curses.can_change_color():
        return {}
    saved = {}
    for idx, rgb in PALETTE_OVERRIDES.items():
        try:
            saved[idx] = curses.color_content(idx)
            curses.init_color(idx, *rgb)
        except curses.error:
            pass
    return saved


def restore_palette(saved):
    for idx, rgb in saved.items():
        try:
            curses.init_color(idx, *rgb)
        except curses.error:
            pass


def init_colors():
    curses.start_color()
    curses.init_pair(P_USED, curses.COLOR_BLUE, curses.COLOR_WHITE)
    curses.init_pair(P_USED_WAVE, curses.COLOR_BLUE, curses.COLOR_YELLOW)
    curses.init_pair(P_UNUSED, curses.COLOR_BLUE, curses.COLOR_WHITE)
    curses.init_pair(P_UNUSED_WAVE, curses.COLOR_BLUE, curses.COLOR_YELLOW)
    curses.init_pair(P_UNMOV, curses.COLOR_BLACK, curses.COLOR_WHITE)
    curses.init_pair(P_UNMOV_WAVE, curses.COLOR_RED, curses.COLOR_YELLOW)
    curses.init_pair(P_BAD, curses.COLOR_RED, curses.COLOR_WHITE)
    curses.init_pair(P_BAD_WAVE, curses.COLOR_BLACK, curses.COLOR_YELLOW)
    curses.init_pair(P_READ, curses.COLOR_RED, curses.COLOR_WHITE)
    curses.init_pair(P_WRITE, curses.COLOR_BLACK, curses.COLOR_WHITE)
    curses.init_pair(P_TITLEBAR, curses.COLOR_WHITE, curses.COLOR_BLACK)
    curses.init_pair(P_ACTIONTEXT, curses.COLOR_YELLOW, curses.COLOR_BLACK)
    curses.init_pair(P_LABELBAR, curses.COLOR_BLACK, curses.COLOR_WHITE)
    curses.init_pair(P_BODY, curses.COLOR_WHITE, curses.COLOR_BLUE)

    curses.init_pair(P_SD_DIALOG, curses.COLOR_BLACK, curses.COLOR_GREEN)
    curses.init_pair(P_SD_TITLE, curses.COLOR_WHITE, curses.COLOR_GREEN)
    curses.init_pair(P_SD_UNUSED, curses.COLOR_BLACK, curses.COLOR_BLACK)
    curses.init_pair(P_SD_SOME_USED, curses.COLOR_BLACK, curses.COLOR_MAGENTA)
    curses.init_pair(P_SD_USED, curses.COLOR_BLACK, curses.COLOR_CYAN)
    curses.init_pair(P_SD_BAD, curses.COLOR_RED, curses.COLOR_BLACK)
    curses.init_pair(P_SD_WAVE, curses.COLOR_BLACK, curses.COLOR_YELLOW)
    curses.init_pair(P_SD_BAD_WAVE, curses.COLOR_RED, curses.COLOR_YELLOW)
    curses.init_pair(P_SD_SHADOW, curses.COLOR_BLACK, curses.COLOR_BLACK)


def build_disk(total, bad_weight=BAD_LEVELS[BAD_DEFAULT_IDX], unmov_weight=UNMOV_LEVELS[UNMOV_DEFAULT_IDX]):
    """Genera il disco a 'chiazze' contigue (run) per un look realistico."""
    run_specs = [
        (STATE_FREE, 0.32, (3, 25)),
        (STATE_FILE, 0.45, (3, 30)),
        (STATE_UNMOV, unmov_weight, (2, 15)),
        (STATE_BAD, bad_weight, (1, 3)),
    ]
    types = [s[0] for s in run_specs]
    weights = [s[1] for s in run_specs]
    ranges = {s[0]: s[2] for s in run_specs}

    disk = []
    while len(disk) < total:
        state = random.choices(types, weights=weights)[0]
        lo, hi = ranges[state]
        length = min(random.randint(lo, hi), total - len(disk))
        disk.extend([state] * length)
    return disk


def plan_moves(disk):
    """Compatta i blocchi Used verso l'inizio, lasciando fissi Unmovable/Bad."""
    work = disk[:]
    n = len(work)
    moves = []
    f = 0
    while True:
        while f < n and work[f] != STATE_FREE:
            f += 1
        if f >= n:
            break
        m = n - 1
        while m > f and work[m] != STATE_FILE:
            m -= 1
        if m <= f:
            break
        moves.append((m, f))
        work[m] = STATE_FREE
        work[f] = STATE_FILE
        f += 1
    return moves


def pick_fake_relocations(disk, moves, fraction=0.10):
    """Sceglie una piccola percentuale di blocchi Used già a posto (mai
    toccati da una mossa vera, dentro tratti già contigui) e li abbina a un
    partner Used a caso sul disco: pura animazione, il disco non cambia
    davvero (entrambi restano Used)."""
    n = len(disk)
    gaps = []
    prev_end = 0
    for _, dst in moves:
        if dst > prev_end:
            gaps.append((prev_end, dst))
        prev_end = dst + 1
    if prev_end < n:
        gaps.append((prev_end, n))

    candidates = [i for lo, hi in gaps for i in range(lo, hi) if disk[i] == STATE_FILE]
    all_file = [i for i, s in enumerate(disk) if s == STATE_FILE]
    if not candidates or len(all_file) < 2:
        return {}

    k = int(len(candidates) * fraction)
    chosen = random.sample(candidates, k) if k > 0 else []

    fake_map = {}
    for pos in chosen:
        partner = pos
        for _ in range(10):
            partner = random.choice(all_file)
            if partner != pos:
                break
        fake_map[pos] = partner
    return fake_map


def build_steps(total, moves, with_scan, fake_map=None):
    """Il 3° campo porta l'informazione per calcolare il fronte di avanzamento
    reale: per 'read' è il dst della mossa (non ancora risolto), per 'write'
    è il src da liberare (usato anche per il commit dello stato).
    Le finte rilocazioni ('fakeread'/'fakewrite') si comportano allo stesso
    modo per onda/overlay ma non modificano mai il disco."""
    fake_map = fake_map or {}
    steps = [('scan', i, None) for i in range(total)] if with_scan else []

    def fake_steps_up_to(limit, start):
        for pos in sorted(p for p in fake_map if start <= p < limit):
            partner = fake_map[pos]
            steps.append(('fakeread', partner, pos))
            steps.append(('fakewrite', pos, partner))

    prev_end = 0
    for src, dst in moves:
        fake_steps_up_to(dst, prev_end)
        steps.append(('read', src, dst))
        steps.append(('write', dst, src))
        prev_end = dst + 1
    fake_steps_up_to(total, prev_end)
    return steps


def draw_top_bar(stdscr, width):
    try:
        stdscr.addstr(0, 0, " Optimize".ljust(width)[:width], curses.color_pair(P_TITLEBAR))
        right = "Esc=Stop Defrag "
        stdscr.addstr(0, max(0, width - len(right)), right, curses.color_pair(P_TITLEBAR))
    except curses.error:
        pass


def draw_grid(stdscr, disk, grid_y, cols, wave_count, overlay, cells=None):
    """Disegna le celle indicate da 'cells' (tutte, se None)."""
    read_idx = overlay[0] if overlay else None
    write_idx = overlay[1] if overlay else None
    for i in (range(len(disk)) if cells is None else cells):
        state = disk[i]
        y = grid_y + i // cols
        x = i % cols
        if i == read_idx:
            ch, pair, attr = READ_CHAR, P_READ, curses.A_BOLD
        elif i == write_idx:
            ch, pair, attr = WRITE_CHAR, P_WRITE, curses.A_BOLD
        else:
            waved = i < wave_count
            if state == STATE_FREE:
                ch, attr = UNUSED_CHAR, curses.A_DIM
                pair = P_UNUSED_WAVE if waved else P_UNUSED
            elif state == STATE_FILE:
                ch, attr = USED_CHAR, curses.A_BOLD
                pair = P_USED_WAVE if waved else P_USED
            elif state == STATE_UNMOV:
                ch, attr = UNMOV_CHAR, curses.A_BOLD
                pair = P_UNMOV_WAVE if waved else P_UNMOV
            else:  # STATE_BAD
                ch, attr = BAD_CHAR, curses.A_BOLD
                pair = P_BAD_WAVE if waved else P_BAD
        try:
            stdscr.addch(y, x, ch, curses.color_pair(pair) | attr)
        except curses.error:
            pass


def fill_rect(stdscr, y0, x0, h, w, pair, ch=' '):
    row = ch * w
    for y in range(y0, y0 + h):
        try:
            stdscr.addstr(y, x0, row, curses.color_pair(pair))
        except curses.error:
            pass


def put(stdscr, y, x, ch, attr=0):
    """addstr/addch che ignora ciò che cade fuori dallo schermo."""
    try:
        if isinstance(ch, str):
            stdscr.addstr(y, x, ch, attr)
        else:
            stdscr.addch(y, x, ch, attr)
    except curses.error:
        pass


def draw_box(stdscr, y0, x0, h, w, title, pair=P_BODY, title_pair=None):
    attr = curses.color_pair(pair)
    for x in range(x0 + 1, x0 + w - 1):
        put(stdscr, y0, x, curses.ACS_HLINE, attr)
        put(stdscr, y0 + h - 1, x, curses.ACS_HLINE, attr)
    for y in range(y0 + 1, y0 + h - 1):
        put(stdscr, y, x0, curses.ACS_VLINE, attr)
        put(stdscr, y, x0 + w - 1, curses.ACS_VLINE, attr)
    put(stdscr, y0, x0, curses.ACS_ULCORNER, attr)
    put(stdscr, y0, x0 + w - 1, curses.ACS_URCORNER, attr)
    put(stdscr, y0 + h - 1, x0, curses.ACS_LLCORNER, attr)
    put(stdscr, y0 + h - 1, x0 + w - 1, curses.ACS_LRCORNER, attr)
    label = f" {title} "
    put(stdscr, y0, x0 + max(1, (w - len(label)) // 2), label,
        curses.color_pair(title_pair if title_pair is not None else pair) | curses.A_BOLD)


def format_hms(seconds):
    seconds = max(0, int(seconds))
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def draw_status_box(stdscr, y0, x0, w, h, cluster, percent, elapsed, speed_mult, bad_weight, unmov_weight):
    draw_box(stdscr, y0, x0, h, w, "Status")
    inner_w = w - 4
    line = f"Cluster {cluster:,}"
    pct = f"{percent:.0f}%"
    try:
        stdscr.addstr(y0 + 1, x0 + 2, line[:inner_w - len(pct) - 1], curses.color_pair(P_BODY))
        stdscr.addstr(y0 + 1, x0 + w - 2 - len(pct), pct, curses.color_pair(P_BODY))
    except curses.error:
        pass

    bar_w = inner_w
    filled = int(bar_w * percent / 100.0)
    try:
        stdscr.addstr(y0 + 2, x0 + 2, ('█' * filled), curses.color_pair(P_BODY) | curses.A_BOLD)
        stdscr.addstr(y0 + 2, x0 + 2 + filled, ('▒' * (bar_w - filled)), curses.color_pair(P_BODY) | curses.A_DIM)
    except curses.error:
        pass

    elapsed_line = f"Elapsed Time: {format_hms(elapsed)}"
    speed_line = f"Speed: {speed_mult:g}x  (+/-)"
    bad_line = f"Bad: {bad_weight * 100:.0f}%  (b/B)"
    unmov_line = f"Unmovable: {unmov_weight * 100:.0f}%  (x/X)"
    col2 = x0 + w // 3
    col3 = x0 + (2 * w) // 3
    try:
        stdscr.addstr(y0 + 3, x0 + max(2, (w - len(elapsed_line)) // 2), elapsed_line, curses.color_pair(P_BODY))
        stdscr.addstr(y0 + 4, x0 + 2, speed_line, curses.color_pair(P_BODY))
        stdscr.addstr(y0 + 4, col2, bad_line, curses.color_pair(P_BODY))
        stdscr.addstr(y0 + 4, col3, unmov_line, curses.color_pair(P_BODY))
    except curses.error:
        pass


def draw_legend_box(stdscr, y0, x0, w, h, clusters_per_block):
    draw_box(stdscr, y0, x0, h, w, "Legend")
    col2 = x0 + w // 2
    rows = [
        ((USED_CHAR, P_USED, 0, "Used"), (UNUSED_CHAR, P_UNUSED, curses.A_DIM, "Unused")),
        ((READ_CHAR, P_READ, curses.A_BOLD, "Reading"), (WRITE_CHAR, P_WRITE, curses.A_BOLD, "Writing")),
        ((BAD_CHAR, P_BAD, curses.A_BOLD, "Bad"), (UNMOV_CHAR, P_UNMOV, curses.A_BOLD, "Unmovable")),
    ]
    for r, (left, right) in enumerate(rows):
        for (ch, pair, attr, label), col in ((left, x0 + 2), (right, col2)):
            try:
                stdscr.addch(y0 + 1 + r, col, ch, curses.color_pair(pair) | attr)
                stdscr.addstr(y0 + 1 + r, col + 2, f"- {label}", curses.color_pair(P_BODY))
            except curses.error:
                pass
    drive_line = f"Drive C:   1 block = {clusters_per_block} clusters"
    try:
        stdscr.addstr(y0 + 5, x0 + max(2, (w - len(drive_line)) // 2), drive_line, curses.color_pair(P_BODY))
    except curses.error:
        pass


def draw_action_bar(stdscr, height, width, action_text):
    y = height - 1
    left_w = width // 2
    left_text = f" {action_text}".ljust(left_w)[:left_w]
    try:
        stdscr.addstr(y, 0, left_text, curses.color_pair(P_ACTIONTEXT))
    except curses.error:
        pass
    right_w = width - left_w
    label = "Microsoft Defrag"
    right_text = label.rjust(right_w - 1).ljust(right_w)[:right_w - 1]
    try:
        stdscr.addstr(y, left_w, right_text, curses.color_pair(P_LABELBAR))
    except curses.error:
        pass


def classify_group(states):
    """Scandisk non sposta nulla: gli Unmovable sono semplicemente Used."""
    if STATE_BAD in states:
        return 'bad'
    used = sum(1 for s in states if s in (STATE_FILE, STATE_UNMOV))
    if used == 0:
        return 'unused'
    if used == len(states):
        return 'used'
    return 'some_used'


# stato -> (glyph, pair normale, pair su banda gialla già esaminata, attr)
CATEGORY_STYLE = {
    'bad': (BAD_CHAR, P_SD_BAD, P_SD_BAD_WAVE, curses.A_BOLD),
    'unused': (' ', P_SD_UNUSED, P_SD_WAVE, 0),
    'used': (DOT_CHAR, P_SD_USED, P_SD_WAVE, curses.A_BOLD),
    'some_used': (DOT_CHAR, P_SD_SOME_USED, P_SD_WAVE, curses.A_BOLD),
}


def draw_scandisk_grid(stdscr, disk, total, grid_y, grid_x, grid_w, per_group, group_count, wave_count,
                       groups=None):
    """Nessun movimento dati qui: solo la banda 'esaminata' (wave_count) cresce.
    Disegna i gruppi indicati da 'groups' (tutti, se None)."""
    for g in (range(group_count) if groups is None else groups):
        start = g * per_group
        end = min(total, start + per_group)
        if start >= end:
            break
        y = grid_y + g // grid_w
        x = grid_x + g % grid_w
        category = classify_group(disk[start:end])
        ch, normal_pair, wave_pair, attr = CATEGORY_STYLE[category]
        pair = wave_pair if start < wave_count else normal_pair
        try:
            stdscr.addch(y, x, ch, curses.color_pair(pair) | attr)
        except curses.error:
            pass


def draw_scandisk_dialog(stdscr, dialog_y0, dialog_x0, dialog_h, dialog_w, panel_x0):
    """Parte fissa della finestra: ombra, bordi, divisori, pulsanti."""
    # ombra proiettata sullo sfondo blu, offset in basso-a-destra
    fill_rect(stdscr, dialog_y0 + 1, dialog_x0 + 2, dialog_h, dialog_w, P_SD_SHADOW)

    fill_rect(stdscr, dialog_y0 + 1, dialog_x0 + 1, dialog_h - 2, dialog_w - 2, P_SD_DIALOG)
    draw_box(stdscr, dialog_y0, dialog_x0, dialog_h, dialog_w, "Surface Scan",
              pair=P_SD_DIALOG, title_pair=P_SD_TITLE)

    # divisore verticale griglia | pannello testo, e orizzontale sopra i bottoni
    divider_x = panel_x0 - 2
    button_y = dialog_y0 + dialog_h - 2
    divider_y = button_y - 1
    stdscr.attron(curses.color_pair(P_SD_DIALOG))
    try:
        for y in range(dialog_y0 + 1, divider_y):
            stdscr.addch(y, divider_x, curses.ACS_VLINE)
        stdscr.addch(dialog_y0, divider_x, curses.ACS_TTEE)
        stdscr.addch(divider_y, divider_x, curses.ACS_BTEE)
        for x in range(dialog_x0 + 1, dialog_x0 + dialog_w - 1):
            if x != divider_x:
                stdscr.addch(divider_y, x, curses.ACS_HLINE)
        stdscr.addch(divider_y, dialog_x0, curses.ACS_LTEE)
        stdscr.addch(divider_y, dialog_x0 + dialog_w - 1, curses.ACS_RTEE)
    except curses.error:
        pass
    finally:
        stdscr.attroff(curses.color_pair(P_SD_DIALOG))

    buttons = "◄ Tab=Vista ►      ◄ Esc=Stop ►"
    put(stdscr, button_y, dialog_x0 + max(1, (dialog_w - len(buttons)) // 2),
        buttons, curses.color_pair(P_SD_DIALOG) | curses.A_BOLD)


def draw_scandisk_panel(stdscr, dialog_y0, panel_x0, panel_w,
                        cluster, total_clusters, found_bad, per_group, clusters_per_block,
                        elapsed, speed_mult, action_text):
    """Testi a destra della griglia, aggiornati a ogni passo."""
    lines = [
        "Drive C:",
        "",
        f"{total_clusters:,} clusters",
        f"{cluster:,} examined",
        f"{found_bad:,} found bad",
        "",
        f"[{DOT_CHAR}] = {per_group * clusters_per_block:,} clusters",
        "",
    ]
    legend = [
        (' ', P_SD_UNUSED, 0, "unused clusters"),
        (DOT_CHAR, P_SD_SOME_USED, curses.A_BOLD, "some used clusters"),
        (DOT_CHAR, P_SD_USED, curses.A_BOLD, "used clusters"),
        (BAD_CHAR, P_SD_BAD, curses.A_BOLD, "some bad clusters"),
    ]

    y = dialog_y0 + 1
    for line in lines:
        try:
            stdscr.addstr(y, panel_x0, line[:panel_w], curses.color_pair(P_SD_DIALOG))
        except curses.error:
            pass
        y += 1
    for ch, pair, attr, label in legend:
        try:
            stdscr.addstr(y, panel_x0, ' ' + ch, curses.color_pair(pair) | attr)
            stdscr.addstr(y, panel_x0 + 3, label[:panel_w - 3], curses.color_pair(P_SD_DIALOG))
        except curses.error:
            pass
        y += 1

    y += 1
    for line in (f"Elapsed Time: {format_hms(elapsed)}",
                 f"Speed: {speed_mult:g}x  (+/-)",
                 action_text):
        try:
            stdscr.addstr(y, panel_x0, line[:panel_w], curses.color_pair(P_SD_DIALOG))
        except curses.error:
            pass
        y += 1


def draw_scandisk_bottom_strip(stdscr, height, width, percent):
    y = height - 1
    bar_w = max(0, min(30, width - 20))
    filled = int(bar_w * percent / 100.0)
    text = f"{percent:.0f}% complete "
    try:
        stdscr.addstr(y, 0, text, curses.color_pair(P_BODY) | curses.A_BOLD)
        if bar_w > 0:
            stdscr.addstr(y, len(text), '█' * filled, curses.color_pair(P_LABELBAR))
            stdscr.addstr(y, len(text) + filled, '▒' * (bar_w - filled), curses.color_pair(P_UNUSED) | curses.A_DIM)
    except curses.error:
        pass


def wait_key(stdscr, msg):
    height, width = stdscr.getmaxyx()
    box_w = min(width - 2, len(msg) + 6)
    box_h = 3
    y0 = height // 2 - 1
    x0 = max(0, (width - box_w) // 2)
    draw_box(stdscr, y0, x0, box_h, box_w, "Optimize")
    put(stdscr, y0 + 1, x0 + 2, msg[:max(0, box_w - 4)], curses.color_pair(P_BODY) | curses.A_BOLD)
    stdscr.refresh()
    stdscr.nodelay(False)
    while stdscr.getch() == curses.KEY_RESIZE:
        pass


def wait_for_room(stdscr):
    """Se il terminale è troppo piccolo lo dice e aspetta che venga allargato.
    Ritorna False se si vuole uscire."""
    stdscr.nodelay(False)
    try:
        while True:
            curses.update_lines_cols()
            height, width = stdscr.getmaxyx()
            if height >= MIN_HEIGHT and width >= MIN_WIDTH:
                return True
            stdscr.erase()
            msg = f"Allarga la finestra: {MIN_WIDTH}x{MIN_HEIGHT}"
            put(stdscr, height // 2, 0, msg[:max(0, width - 1)], curses.color_pair(P_BODY) | curses.A_BOLD)
            stdscr.refresh()
            if stdscr.getch() in (27, ord('q')):
                return False
    finally:
        stdscr.nodelay(True)


def handle_speed_key(key, speed_idx):
    if key in (ord('+'), ord('=')):
        return min(len(SPEED_LEVELS) - 1, speed_idx + 1)
    if key in (ord('-'), ord('_')):
        return max(0, speed_idx - 1)
    return speed_idx


def handle_density_key(key, bad_idx, unmov_idx):
    """b/B regolano la densità di Bad, x/X quella di Unmovable. Ritorna i
    nuovi indici e True se qualcosa è cambiato (serve rigenerare il disco)."""
    if key == ord('b') and bad_idx > 0:
        return bad_idx - 1, unmov_idx, True
    if key == ord('B') and bad_idx < len(BAD_LEVELS) - 1:
        return bad_idx + 1, unmov_idx, True
    if key == ord('x') and unmov_idx > 0:
        return bad_idx, unmov_idx - 1, True
    if key == ord('X') and unmov_idx < len(UNMOV_LEVELS) - 1:
        return bad_idx, unmov_idx + 1, True
    return bad_idx, unmov_idx, False


def main(stdscr, with_scan):
    curses.curs_set(0)
    saved_palette = apply_authentic_palette()
    try:
        _run(stdscr, with_scan)
    finally:
        restore_palette(saved_palette)


def _run(stdscr, with_scan):
    init_colors()
    stdscr.bkgd(' ', curses.color_pair(P_BODY))
    settings = (SPEED_DEFAULT_IDX, BAD_DEFAULT_IDX, UNMOV_DEFAULT_IDX)
    # le dimensioni del disco dipendono dalla finestra: quando cambia, si
    # ricomincia con un disco nuovo tenendo velocità e densità scelte
    while settings is not None and wait_for_room(stdscr):
        settings = _session(stdscr, with_scan, *settings)


def _session(stdscr, with_scan, speed_idx, bad_idx, unmov_idx):
    """Una deframmentazione intera. Ritorna None alla fine (o con Esc), oppure
    velocità e densità correnti se la finestra è stata ridimensionata."""
    height, width = stdscr.getmaxyx()

    # --- layout skin "Optimize" (schermo blu pieno) ---
    bottom_box_h = 7
    bottom_reserved = bottom_box_h + 1  # riquadri + barra azione
    top_margin = 1
    grid_y = top_margin
    grid_h = max(3, height - top_margin - bottom_reserved)
    cols = max(10, width)
    total = grid_h * cols

    status_w = width // 2 - 1
    legend_x = status_w + 2
    legend_w = width - legend_x
    box_y = height - bottom_reserved

    # --- layout skin "Surface Scan" (finestra grigia su sfondo blu) ---
    ss_margin = 2
    dialog_x0 = ss_margin
    dialog_w = max(20, width - 2 * ss_margin)
    dialog_y0 = 1
    dialog_h = max(10, height - dialog_y0 - 2)  # -1 riga vuota, -1 barra % in fondo

    panel_w = 24
    grid_w_ss = max(5, dialog_w - 2 - panel_w - 2)
    grid_h_ss = max(3, dialog_h - 2 - 1 - 1)  # -2 bordi, -1 riga bottoni, -1 riga divisore
    grid_y_ss = dialog_y0 + 1
    grid_x_ss = dialog_x0 + 1
    panel_x0 = dialog_x0 + 1 + grid_w_ss + 2

    per_group = max(1, -(-total // (grid_w_ss * grid_h_ss)))
    group_count = min(grid_w_ss * grid_h_ss, -(-total // per_group))

    clusters_per_block = random.choice(CLUSTERS_PER_BLOCK_CHOICES)
    total_clusters = total * clusters_per_block

    scandisk_step_delay = TARGET_TOTAL_SECONDS / max(1, group_count)

    # le due viste sono processi indipendenti: Defrag si mette in pausa
    # (avanzamento e cronometro) mentre guardi Scandisk, che invece riparte
    # sempre da zero a ogni ingresso, sul disco così com'è in quel momento
    view_mode = 'defrag'
    defrag_idx = 0
    defrag_elapsed_accum = 0.0
    defrag_segment_start = time.time()
    scandisk_idx = 0
    scandisk_start_time = time.time()

    disk = moves = fake_map = steps = bad_prefix = None
    total_steps = 0
    base_delay = 0.0

    # ultimo fotogramma disegnato (vista, onda, celle in lettura/scrittura):
    # il successivo ridisegna solo ciò che cambia. None = ridisegna tutto.
    drawn = None
    freed = set()  # celle liberate da una scrittura, ancora da ridisegnare

    def regenerate_world():
        """Rigenera il finto disco (nuove densità Bad/Unmovable incluse) e
        riparte da zero: usata all'avvio e ogni volta che b/B/x/X cambiano
        la densità richiesta."""
        nonlocal disk, moves, fake_map, steps, total_steps, bad_prefix, base_delay
        nonlocal view_mode, defrag_idx, defrag_elapsed_accum, defrag_segment_start
        nonlocal scandisk_idx, scandisk_start_time, drawn

        drawn = None
        disk = build_disk(total, BAD_LEVELS[bad_idx], UNMOV_LEVELS[unmov_idx])
        moves = plan_moves(disk)
        fake_map = pick_fake_relocations(disk, moves)
        steps = build_steps(total, moves, with_scan, fake_map)
        total_steps = len(steps)

        # i blocchi Bad non si spostano mai: il conteggio "found bad" fino a
        # un certo punto del disco resta valido per tutta la durata della run
        bad_prefix = [0] * (total + 1)
        for i, state in enumerate(disk):
            bad_prefix[i + 1] = bad_prefix[i] + (1 if state == STATE_BAD else 0)

        base_delay = TARGET_TOTAL_SECONDS / total_steps

        view_mode = 'defrag'
        defrag_idx = 0
        defrag_elapsed_accum = 0.0
        defrag_segment_start = time.time()
        scandisk_idx = 0
        scandisk_start_time = time.time()

    regenerate_world()

    def render_defrag(wave_count, percent, cluster, elapsed, overlay, action_text):
        nonlocal drawn
        marked = {i for i in overlay or () if i is not None}
        if drawn is not None and drawn[0] == 'defrag':
            _, old_wave, old_marked = drawn
            cells = set(range(min(old_wave, wave_count), max(old_wave, wave_count))) | old_marked | marked
        else:
            cells = None
            stdscr.erase()
            draw_top_bar(stdscr, width)
            draw_legend_box(stdscr, box_y, legend_x, legend_w, bottom_box_h, clusters_per_block)
        draw_grid(stdscr, disk, grid_y, cols, wave_count, overlay,
                  None if cells is None else cells | freed)
        freed.clear()
        drawn = ('defrag', wave_count, marked)
        draw_status_box(stdscr, box_y, 0, status_w, bottom_box_h, cluster, percent, elapsed,
                         SPEED_LEVELS[speed_idx], BAD_LEVELS[bad_idx], UNMOV_LEVELS[unmov_idx])
        draw_action_bar(stdscr, height, width, action_text)
        stdscr.refresh()

    def render_scandisk(wave_count, percent, cluster, elapsed):
        nonlocal drawn
        done = min(group_count, -(-wave_count // per_group))
        if drawn is not None and drawn[0] == 'scandisk':
            groups = range(min(drawn[1], done), max(drawn[1], done))
        else:
            groups = None
            stdscr.erase()
            draw_scandisk_dialog(stdscr, dialog_y0, dialog_x0, dialog_h, dialog_w, panel_x0)
        drawn = ('scandisk', done, set())
        draw_scandisk_panel(stdscr, dialog_y0, panel_x0, panel_w,
                            cluster, total_clusters, bad_prefix[wave_count], per_group, clusters_per_block,
                            elapsed, SPEED_LEVELS[speed_idx], "Scanning...")
        draw_scandisk_grid(stdscr, disk, total, grid_y_ss, grid_x_ss, grid_w_ss, per_group,
                            group_count, wave_count, groups)
        draw_scandisk_bottom_strip(stdscr, height, width, percent)
        stdscr.refresh()

    while True:
        if view_mode == 'defrag':
            if defrag_idx >= total_steps:
                break
            kind, idx, extra = steps[defrag_idx]
            frac = defrag_idx / total_steps
            percent = frac * 100.0
            cluster = int(frac * total_clusters)
            elapsed = defrag_elapsed_accum + (time.time() - defrag_segment_start)
            delay = max(0.0008, base_delay / SPEED_LEVELS[speed_idx])

            # fronte di avanzamento reale (non una percentuale approssimata):
            # segue esattamente il blocco appena risolto, cluster per cluster
            if kind == 'scan':
                wave_count = idx + 1
                overlay = (idx, None)
                action_text = "Reading..."
            elif kind in ('read', 'fakeread'):
                wave_count = extra  # dst della mossa, non ancora risolto
                overlay = (idx, None)
                action_text = "Reading..."
            else:  # write / fakewrite
                wave_count = idx + 1  # idx è il dst, ora risolto
                overlay = (None, idx)
                action_text = "Writing..."

            render_defrag(wave_count, percent, cluster, elapsed, overlay, action_text)

            key = stdscr.getch()
            if key in (27, ord('q')):
                return None
            if key == curses.KEY_RESIZE:
                return speed_idx, bad_idx, unmov_idx
            if key == 9:  # Tab: passa a Scandisk, Defrag va in pausa
                defrag_elapsed_accum += time.time() - defrag_segment_start
                view_mode = 'scandisk'
                scandisk_idx = 0
                scandisk_start_time = time.time()
            new_bad_idx, new_unmov_idx, density_changed = handle_density_key(key, bad_idx, unmov_idx)
            if density_changed:
                bad_idx, unmov_idx = new_bad_idx, new_unmov_idx
                regenerate_world()
                continue
            new_speed_idx = handle_speed_key(key, speed_idx)
            if new_speed_idx != speed_idx:
                speed_idx = new_speed_idx
                drawn = None  # la scritta può accorciarsi: si ridisegna tutto
            time.sleep(delay)

            if kind == 'write':
                disk[idx] = STATE_FILE
                disk[extra] = STATE_FREE
                freed.add(extra)
            defrag_idx += 1

        else:  # scandisk
            wave_count = min(total, scandisk_idx * per_group)
            percent = (scandisk_idx / group_count * 100.0) if group_count else 100.0
            cluster = int(percent / 100.0 * total_clusters)
            elapsed = time.time() - scandisk_start_time
            delay = max(0.0008, scandisk_step_delay / SPEED_LEVELS[speed_idx])

            render_scandisk(wave_count, percent, cluster, elapsed)

            key = stdscr.getch()
            if key in (27, ord('q')):
                return None
            if key == curses.KEY_RESIZE:
                return speed_idx, bad_idx, unmov_idx
            if key == 9:  # Tab: torna a Defrag, riprende da dove si era fermato
                view_mode = 'defrag'
                defrag_segment_start = time.time()
            new_bad_idx, new_unmov_idx, density_changed = handle_density_key(key, bad_idx, unmov_idx)
            if density_changed:
                bad_idx, unmov_idx = new_bad_idx, new_unmov_idx
                regenerate_world()
                continue
            new_speed_idx = handle_speed_key(key, speed_idx)
            if new_speed_idx != speed_idx:
                speed_idx = new_speed_idx
                drawn = None  # la scritta può accorciarsi: si ridisegna tutto
            time.sleep(delay)

            if scandisk_idx < group_count:
                scandisk_idx += 1

    elapsed = defrag_elapsed_accum + (time.time() - defrag_segment_start)
    render_defrag(total, 100.0, total_clusters, elapsed, None, "")
    wait_key(stdscr, "Optimization Complete. Press any key to exit.")
    return None


def parse_args():
    parser = argparse.ArgumentParser(description="Finto Microsoft Defrag (MS-DOS 6.x)")
    parser.add_argument("--scan", action="store_true",
                        help="esegue anche la fase iniziale di analisi/lettura (di default disattivata)")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    curses.wrapper(main, args.scan)
