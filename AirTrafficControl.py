"""Air Traffic Control - A airport simulation made with Pygame."""

import math
import random
import copy
import json
from pathlib import Path
from datetime import datetime



# 1. Aircraft and simulation rules
# Set the size of the radar and the airport locations.
W, H = 760, 550
RUNWAY_START = (355, 275)
RUNWAY_END = (495, 275)
APPROACH = (215, 275)
EXIT = (735, 110)
GATE = (425, 350)


# Find the distance between two points.
def distance(x1, y1, x2, y2):
    return math.hypot(x2 - x1, y2 - y1)


# Find the heading from the plane to a point on the radar.
def heading_to(x, y, target):
    return math.degrees(math.atan2(target[0] - x, y - target[1])) % 360


# Change a value gradually without going past the target.
def move_toward(value, target, step):
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


# Store all the information for one plane in a dictionary.
def make_plane(name, x, y, heading, altitude, speed, fuel, status="arrival"):
    return {"name": name, "x": x, "y": y, "heading": heading,
            "target_heading": heading, "altitude": altitude,
            "target_altitude": altitude, "speed": speed, "target_speed": speed,
            "fuel": fuel, "status": status, "stage": 0, "wait": 0.0,
            "trail": [], "trail_time": 0.0, "hold": [], "hold_index": 0, "emergency": None}


# Settings for the three difficulty levels.
DIFFICULTIES = {
    "Easy": {"time": 180, "arrival": 36, "departure": 50, "max_planes": 5, "fuel_rate": 0.75, "goal": 4, "emergency_interval": 75},
    "Normal": {"time": 180, "arrival": 24, "departure": 38, "max_planes": 7, "fuel_rate": 1.0, "goal": 6, "emergency_interval": 48},
    "Hard": {"time": 180, "arrival": 13, "departure": 25, "max_planes": 8, "fuel_rate": 1.4, "goal": 8, "emergency_interval": 30},
}


# Create the starting planes and reset the score, timer and other game values.
def new_game(difficulty="Normal"):
    rules = DIFFICULTIES[difficulty]
    return {"planes": [
        make_plane("VX101", 92, 125, 110, 6000, 220, 86),
        make_plane("VX202", 640, 95, 225, 9000, 200, 64),
        make_plane("VX303", 610, 460, 305, 4000, 190, 38),
        make_plane("VX404", *GATE, 90, 0, 0, 100, "waiting"),
    ], "runway": None, "score": 0, "landed": 0, "departed": 0,
        "missed": 0, "alerts": 0, "active_pairs": set(), "elapsed": 0.0,
        "spawn_in": rules["arrival"], "depart_in": rules["departure"], "next_id": 505,
        "difficulty": difficulty, "rules": rules.copy(), "finished": False,
        "messages": ["Sector ready. Select an aircraft to issue commands."],
        "order": "fuel", "predicted": {}, "prediction_in": 0,
        "emergency_in": rules["emergency_interval"], "emergencies": 0,
        "emergencies_handled": 0, "tutorial": False}


# Save the last five messages with the time they happened.
def log(game, message):
    seconds = int(game["elapsed"])
    game["messages"].append(f"{seconds // 60:02d}:{seconds % 60:02d}  {message}")
    game["messages"] = game["messages"][-5:]


# Use linear search to find a plane by its name.
def find_plane(game, name):
    for plane in game["planes"]:
        if plane["name"] == name:
            return plane
    return None


def priority_queue(game):
    # Use insertion sort to order the arriving planes without changing the main list.
    queue = []
    for plane in game["planes"]:
        if plane["status"] == "arrival":
            queue.append(plane)
    for i in range(1, len(queue)):
        current = queue[i]
        j = i - 1
        while j >= 0:
            # Emergencies come first, then sort by fuel or waiting time.
            if bool(current["emergency"]) != bool(queue[j]["emergency"]):
                comes_first = bool(current["emergency"])
            elif game["order"] == "fuel":
                comes_first = current["fuel"] < queue[j]["fuel"]
            else:
                comes_first = current["wait"] > queue[j]["wait"]
            if not comes_first:
                break
            # Shift the previous plane to the right to make room for the current one.
            queue[j + 1] = queue[j]
            j -= 1
        queue[j + 1] = current
    return queue


def release_runway(game, plane):
    if game["runway"] == plane["name"]:
        game["runway"] = None


# Remove a finished plane and update the score.
def finish_plane(game, plane, result):
    release_runway(game, plane)
    game["planes"].remove(plane)
    if result == "landed":
        game["landed"] += 1
        if plane["emergency"]:
            game["emergencies_handled"] += 1
            log(game, plane["name"] + " emergency resolved.")
        game["score"] += 100
        log(game, plane["name"] + " landed safely. +100")
    elif result == "departed":
        game["departed"] += 1
        game["score"] += 100
        log(game, plane["name"] + " departed safely. +100")
    else:
        game["missed"] += 1
        game["score"] -= 75
        log(game, plane["name"] + " " + result + ". -75")


# Only let a plane land or take off when the runway is free.
def clearance(game, plane):
    if plane is None:
        return
    if plane["status"] not in ("arrival", "waiting"):
        log(game, "Aircraft already has a clearance.")
    elif game["runway"] is not None:
        log(game, "Runway reserved by " + game["runway"] + ".")
    else:
        game["runway"] = plane["name"]
        plane["stage"] = 0
        plane["hold"] = []
        if plane["status"] == "arrival":
            plane["status"] = "landing"
            log(game, plane["name"] + " cleared for auto approach.")
        else:
            plane["status"] = "takeoff"
            log(game, plane["name"] + " cleared for auto departure.")


# Cancel a landing before the plane starts its final approach.
def cancel_clearance(game, plane):
    if plane and plane["status"] == "landing" and plane["stage"] == 0:
        release_runway(game, plane)
        plane["status"] = "arrival"
        plane["target_heading"] = 270
        plane["target_altitude"] = max(4000, plane["altitude"])
        plane["target_speed"] = 200
        log(game, plane["name"] + " approach cancelled.")
    else:
        log(game, "Cancel is only available before final approach.")


# Change the target heading, altitude or speed within the game limits.
def change_command(plane, key, amount):
    if not plane or plane["status"] != "arrival":
        return
    name = "target_" + key
    value = plane[name] + amount
    if key == "heading":
        plane["hold"] = []
        plane[name] = value % 360
    elif key == "altitude":
        plane[name] = max(1000, min(12000, value))
    elif key == "speed":
        plane[name] = max(120, min(300, value))



def toggle_hold(game, plane):
    if not plane or plane["status"] != "arrival":
        return
    if plane["hold"]:
        plane["hold"] = []
        log(game, plane["name"] + " resumed manual flight.")
        return
    # Make a rectangular path near the plane so it can wait for the runway.
    if plane["y"] < H / 2:
        y = 105
    else:
        y = 365
    if plane["x"] < W / 2:
        x = 115
    else:
        x = 470
    points = [(x, y), (x + 170, y), (x + 170, y + 85), (x, y + 85)]
    plane["hold"] = points
    # Find the closest corner of the holding path to start from.
    closest_index = 0
    closest_distance = distance(plane["x"], plane["y"], *points[0])
    for i in range(1, len(points)):
        d = distance(plane["x"], plane["y"], *points[i])
        if d < closest_distance:
            closest_distance = d
            closest_index = i
    plane["hold_index"] = closest_index
    log(game, plane["name"] + " entered holding route.")


def steer(plane, dt):
    # Turn in the shortest direction, even when crossing 0 degrees.
    difference = (plane["target_heading"] - plane["heading"] + 180) % 360 - 180
    turn = max(-45 * dt, min(45 * dt, difference))
    plane["heading"] = (plane["heading"] + turn) % 360
    plane["speed"] = move_toward(plane["speed"], plane["target_speed"], 55 * dt)
    plane["altitude"] = move_toward(plane["altitude"], plane["target_altitude"], 700 * dt)
    # Convert degrees to radians for sin and cos. The screen y-axis points down.
    angle = math.radians(plane["heading"])
    plane["x"] += math.sin(angle) * plane["speed"] * 0.14 * dt
    plane["y"] -= math.cos(angle) * plane["speed"] * 0.14 * dt


def follow_point(plane, target, speed, altitude, dt):
    # Move the plane towards the next point on its route.
    remaining = distance(plane["x"], plane["y"], *target)
    plane["altitude"] = move_toward(plane["altitude"], altitude, 1000 * dt)
    plane["target_altitude"] = altitude
    plane["speed"] = speed
    plane["target_speed"] = speed
    if remaining > 0:
        plane["heading"] = heading_to(plane["x"], plane["y"], target)
        plane["target_heading"] = plane["heading"]
        fraction = min(1, speed * 0.14 * dt / remaining)
        plane["x"] += (target[0] - plane["x"]) * fraction
        plane["y"] += (target[1] - plane["y"]) * fraction
    return remaining <= speed * 0.14 * dt and abs(plane["altitude"] - altitude) < 1


# Update the plane depending on whether it is flying, landing or taking off.
def update_plane(game, plane, dt):
    status = plane["status"]
    if status == "waiting":
        plane["wait"] += dt
        return
    plane["trail_time"] += dt
    if plane["trail_time"] >= 0.45:
        plane["trail"].append((plane["x"], plane["y"]))
        plane["trail"] = plane["trail"][-14:]
        plane["trail_time"] = 0
    if status == "arrival":
        plane["wait"] += dt
        if plane["hold"]:
            target = plane["hold"][plane["hold_index"]]
            if follow_point(plane, target, plane["target_speed"], plane["target_altitude"], dt):
                plane["hold_index"] = (plane["hold_index"] + 1) % len(plane["hold"])
        else:
            steer(plane, dt)
        if not (-15 <= plane["x"] <= W + 15 and -15 <= plane["y"] <= H + 15):
            finish_plane(game, plane, "left sector")
            return
    # Move through the landing route one stage at a time.
    elif status == "landing":
        if plane["stage"] == 0:
            if follow_point(plane, APPROACH, 200, 2500, dt):
                plane["stage"] = 1
        elif plane["stage"] == 1:
            if follow_point(plane, RUNWAY_START, 150, 0, dt):
                plane["stage"] = 2
        else:
            if follow_point(plane, RUNWAY_END, 125, 0, dt):
                finish_plane(game, plane, "landed")
                return
    # Move from the gate to the runway, then climb and leave the radar.
    elif status == "takeoff":
        if plane["stage"] == 0:
            if follow_point(plane, RUNWAY_START, 100, 0, dt):
                plane["stage"] = 1
        elif plane["stage"] == 1:
            if follow_point(plane, RUNWAY_END, 180, 0, dt):
                plane["stage"] = 2
        elif plane["stage"] == 2:
            if follow_point(plane, (575, 275), 220, 2500, dt):
                release_runway(game, plane)
                plane["stage"] = 3
        else:
            if follow_point(plane, EXIT, 260, 7000, dt):
                finish_plane(game, plane, "departed")
                return
    # Faster planes and harder difficulties use fuel more quickly.
    plane["fuel"] = max(0, plane["fuel"] - dt * (0.12 + plane["speed"] / 1600) * game["rules"]["fuel_rate"])
    if plane["fuel"] == 0:
        finish_plane(game, plane, "ran out of fuel")


def flying_planes(game):
    # Only planes in the air can have an airborne conflict.
    airborne = []
    for plane in game["planes"]:
        if plane["altitude"] > 0:
            airborne.append(plane)
    return airborne


def check_conflicts(game):
    # Compare each pair of flying planes once to check if they are too close. O(n^2)
    airborne = flying_planes(game)
    pairs = set()
    for i in range(len(airborne)):
        for j in range(i + 1, len(airborne)):
            a, b = airborne[i], airborne[j]
            if (distance(a["x"], a["y"], b["x"], b["y"]) < 38
                    and abs(a["altitude"] - b["altitude"]) < 1100):
                pair = tuple(sorted((a["name"], b["name"])))
                pairs.add(pair)
                # Only subtract points once while the same conflict continues.
                if pair not in game["active_pairs"]:
                    game["alerts"] += 1
                    game["score"] -= 40
                    log(game, "Conflict: " + " / ".join(pair) + ". -40")
    game["active_pairs"] = pairs


# Create an arriving plane with random flight details.
def spawn_arrival(game):
    x, y = random.choice([(35, 80), (710, 70), (720, 490), (40, 480)])
    name = "VX" + str(game["next_id"])
    game["next_id"] += 1
    plane = make_plane(name, x, y, heading_to(x, y, (380, 275)),
                       random.choice([4000, 6000, 8000, 10000]),
                       random.choice([180, 200, 220]), random.randint(40, 95))
    game["planes"].append(plane)
    log(game, name + " entered sector.")


# Add a new plane at the gate.
def spawn_departure(game):
    name = "VX" + str(game["next_id"])
    game["next_id"] += 1
    game["planes"].append(make_plane(name, *GATE, 90, 0, 0, 100, "waiting"))
    log(game, name + " ready for departure.")


# Mark an arrival as an emergency so it gets landing priority.
def declare_emergency(game, plane, kind):
    if plane["status"] != "arrival" or plane["emergency"]:
        return False
    plane["emergency"] = kind
    if kind == "low fuel":
        plane["fuel"] = min(plane["fuel"], 20)
    game["emergencies"] += 1
    log(game, "EMERGENCY: " + plane["name"] + " / " + kind + ". Prioritize landing.")
    return True


def random_emergency(game):
    # Do not start another emergency if one is already happening.
    arrivals = []
    for plane in game["planes"]:
        if plane["emergency"]:
            return
        if plane["status"] == "arrival":
            arrivals.append(plane)
    if arrivals:
        declare_emergency(game, random.choice(arrivals), random.choice(["low fuel", "medical"]))


def predict_conflicts(game, horizon=8, interval=0.5):
    # Copy the whole game so the prediction does not change the actual game.
    shadow = copy.deepcopy(game)
    shadow["messages"] = []
    predictions = {}
    # Move the copied planes in half-second steps to see if they get too close.
    for step in range(1, int(horizon / interval) + 1):
        for plane in shadow["planes"][:]:
            update_plane(shadow, plane, interval)
        airborne = flying_planes(shadow)
        for i in range(len(airborne)):
            for j in range(i + 1, len(airborne)):
                a, b = airborne[i], airborne[j]
                pair = tuple(sorted((a["name"], b["name"])))
                if pair in game["active_pairs"] or pair in predictions:
                    continue
                if (distance(a["x"], a["y"], b["x"], b["y"]) < 38
                        and abs(a["altitude"] - b["altitude"]) < 1100):
                    predictions[pair] = step * interval
    return predictions


def refresh_predictions(game):
    game["predicted"] = predict_conflicts(game)
    game["prediction_in"] = 0.5


# Calculate how many seconds are left in the shift.
def remaining_time(game):
    return max(0, game["rules"]["time"] - game["elapsed"])


# Update the whole game by dt seconds.
def step_game(game, dt):
    if game["finished"] or dt <= 0:
        return
    if not game["tutorial"]:
        dt = min(dt, remaining_time(game))
    game["elapsed"] += dt
    game["spawn_in"] -= dt
    game["depart_in"] -= dt
    # Add new traffic when its timer runs out (except in the tutorial).
    if not game["tutorial"] and game["spawn_in"] <= 0:
        if len(game["planes"]) < game["rules"]["max_planes"]:
            spawn_arrival(game)
        game["spawn_in"] = game["rules"]["arrival"]
    if not game["tutorial"] and game["depart_in"] <= 0:
        departure_waiting = False
        for plane in game["planes"]:
            if plane["status"] == "waiting":
                departure_waiting = True
                break
        if len(game["planes"]) < game["rules"]["max_planes"] and not departure_waiting:
            spawn_departure(game)
        game["depart_in"] = game["rules"]["departure"]
    if not game["tutorial"]:
        game["emergency_in"] -= dt
        if game["emergency_in"] <= 0:
            random_emergency(game)
            game["emergency_in"] = game["rules"]["emergency_interval"]
    # Loop through a copy of the list because planes can be removed here.
    for plane in game["planes"][:]:
        update_plane(game, plane, dt)
    check_conflicts(game)
    game["prediction_in"] -= dt
    # Refresh the warning system every half second.
    if game["prediction_in"] <= 0:
        refresh_predictions(game)
    if not game["tutorial"] and remaining_time(game) <= 0:
        game["finished"] = True


# 2. High scores
SCORE_FILE = Path(__file__).with_name("high_scores.json")


def score_order(row):
    # Negative values put higher scores and more flights first.
    return (-row["score"], row["alerts"], -row["handled"])


# Read saved scores, or start with an empty list for each difficulty.
def load_scores(path=SCORE_FILE):
    scores = {}
    for level in DIFFICULTIES:
        scores[level] = []
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return scores
    if not isinstance(data, dict):
        return scores
    for level in scores:
        rows = data.get(level, [])
        if not isinstance(rows, list):
            continue
        for row in rows:
            if (isinstance(row, dict) and isinstance(row.get("score"), int)
                    and isinstance(row.get("handled"), int)
                    and isinstance(row.get("alerts"), int)
                    and isinstance(row.get("date"), str)):
                scores[level].append(row)
        # Highest score first, then fewer alerts and more completed flights.
        scores[level].sort(key=score_order)
        scores[level] = scores[level][:5]
    return scores


# Save the score only after a completed game, not a tutorial.
def save_result(game, path=SCORE_FILE):
    """Return the updated leaderboard, rank (or None), and save success."""
    scores = load_scores(path)
    if not game["finished"] or game.get("tutorial", False):
        return scores, None, False
    level = game["difficulty"]
    result = {"score": game["score"], "handled": game["landed"] + game["departed"],
              "alerts": game["alerts"], "date": datetime.now().strftime("%Y-%m-%d %H:%M")}
    rows = scores[level]
    rows.append(result)
    rows.sort(key=score_order)
    rank = None
    for i in range(len(rows)):
        if rows[i] is result:
            rank = i + 1
            break
    scores[level] = rows[:5]
    try:
        Path(path).write_text(json.dumps(scores, indent=2))
        saved = True
    except OSError:
        saved = False
    if rank > 5:
        rank = None
    return scores, rank, saved


# 3. Tutorial mode
LESSONS = [
    ("Aircraft controls", ["Select VX101. Change HDG, ALT and SPD using the +/- buttons.",
                           "Then click Hold to put the aircraft into a waiting route."]),
    ("Landing", ["Select VX101 and click Clear for landing. Press Start / Resume.",
                 "Watch the aircraft follow its assisted route to the runway."]),
    ("Takeoff", ["Select VX404 at the gate. Click Clear for takeoff, then Start / Resume.",
                 "Watch the aircraft leave the sector and earn a successful departure."]),
    ("Predictive warnings", ["Two aircraft are approaching each other. Select VX101.",
                              "Raise ALT by 3000 ft, then resume. Avoid conflict for 6 seconds."]),
    ("Emergency priority", ["VX202 has low fuel. It should appear first in the priority queue.",
                            "Clear it for landing, put VX101 in Hold, then resume."]),
]


# Set up the planes needed for the selected practice lesson.
def new_lesson(index):
    game = new_game("Easy")
    game["tutorial"] = True
    game["rules"]["fuel_rate"] = 0.75
    game["messages"] = ["Training mode: no timer, new traffic or saved scores."]
    a = make_plane("VX101", 120, 120, 110, 6000, 220, 90)
    if index in (0, 1):
        game["planes"] = [a]
    elif index == 2:
        game["planes"] = [make_plane("VX404", *GATE, 90, 0, 0, 100, "waiting")]
    elif index == 3:
        game["planes"] = [make_plane("VX101", 170, 235, 90, 6000, 200, 90),
                          make_plane("VX202", 430, 235, 270, 6000, 200, 90)]
    else:
        game["planes"] = [a, make_plane("VX202", 150, 380, 30, 4000, 200, 80)]
        declare_emergency(game, game["planes"][1], "low fuel")
    refresh_predictions(game)
    return game


# Check if the player has completed the current lesson.
def objective_met(game, index):
    a = find_plane(game, "VX101")
    if index == 0:
        # Check that the player used all three controls and put the plane on hold.
        return bool(a and a["hold"] and len(game.get("practice_commands", set())) == 3)
    if index == 1:
        return game["landed"] >= 1
    if index == 2:
        return game["departed"] >= 1
    if index == 3:
        return game["elapsed"] >= 6 and game["alerts"] == 0 and len(game["planes"]) == 2 and not game["predicted"]
    return game["emergencies_handled"] >= 1 and bool(a and a["hold"])


def objective_failed(game, index):
    return game["missed"] > 0 or (index == 3 and game["alerts"] > 0)


# 4. Pygame interface and main loop
WIDTH, HEIGHT = 1280, 900
RADAR_X, RADAR_Y = 30, 126
BG, PANEL, EDGE = '#091116', '#111e25', '#29414a'
GRID, GREEN, MUTED = '#183337', '#71e5b2', '#92aab1'
WHITE, AMBER, RED, BLUE = '#edf5f6', '#f7cb79', '#ff818a', '#86c5fa'
RADAR_BG, INSET = '#081a1c', '#0b151b'
DIM = '#617981'


# Set up Pygame, draw the game and handle player input.
def run():
    import pygame

    pygame.init()
    display=pygame.display.Info()
    scale=min(1, (display.current_w-60)/WIDTH, (display.current_h-100)/HEIGHT)
    scale=max(0.5,scale)
    window = pygame.display.set_mode((round(WIDTH*scale),round(HEIGHT*scale)), pygame.RESIZABLE)
    pygame.display.set_caption('Air Traffic Control')
    screen = pygame.Surface((WIDTH, HEIGHT))
    clock = pygame.time.Clock()
    # Load the fonts once so they can be reused while drawing.
    fonts = {}
    for size in (10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 28, 32, 40, 56, 76):
        fonts[size] = pygame.font.SysFont('arial,helvetica,dejavusans', size)
    mono = {}
    for size in (11, 12, 13, 14, 15, 16, 18, 20, 22, 28, 32, 40):
        mono[size] = pygame.font.SysFont('menlo,consolas,dejavusansmono,monospace', size)
    backdrop = pygame.Surface((WIDTH, HEIGHT))
    for y in range(HEIGHT):
        shade = y / HEIGHT
        pygame.draw.line(backdrop, (9, int(17+5*shade), int(22+6*shade)), (0,y), (WIDTH,y))
    game = new_game()
    page = "menu"
    difficulty = "Normal"
    board_level = "Normal"
    leaderboard = load_scores()
    lesson = 0
    rank = None
    saved = True
    selected = 'VX101'
    paused = True
    rate = 1
    running = True
    buttons = []
    flight_rows = []
    mouse = (0, 0)

    # Draw text at the chosen position.
    def text(message, x, y, color=WHITE, size=14, align='left', fixed=False):
        if fixed:
            font = mono[size]
        else:
            font = fonts[size]
        image = font.render(str(message), True, color)
        rect = image.get_rect()
        if align == 'right':
            rect.topright = (x, y)
        elif align == 'center':
            rect.midtop = (x, y)
        else:
            rect.topleft = (x, y)
        screen.blit(image, rect)

    # Draw a rounded panel or box.
    def box(x, y, w, h, color=PANEL, border=EDGE):
        rect = pygame.Rect(x, y, w, h)
        pygame.draw.rect(screen, color, rect, border_radius=9)
        if border:
            pygame.draw.rect(screen, border, rect, 1, border_radius=9)
        return rect

    # Draw a button and remember its area so clicks can be checked later.
    def button(label, x, y, w, h, action, enabled=True, primary=False):
        rect = pygame.Rect(x, y, w, h)
        hovered = enabled and rect.collidepoint(mouse)
        if not enabled:
            color = INSET
            ink = DIM
        elif primary:
            color = GREEN
            ink = BG
        else:
            color = '#20353d'
            ink = WHITE
        border = EDGE
        if hovered:
            border = GREEN
            if primary:
                color = '#a1f5cd'
            else:
                color = '#31515b'
        box(x, y, w, h, color, border)
        image = fonts[14].render(label, True, ink)
        screen.blit(image, image.get_rect(center=rect.center))
        if enabled:
            buttons.append((rect, action))

    # Draw a progress bar for fuel, time or completed flights.
    def bar(x, y, w, h, fraction, color=GREEN):
        pygame.draw.rect(screen, '#263b43', (x,y,w,h), border_radius=h//2)
        fill = round(w*max(0,min(1,fraction)))
        if fill:
            pygame.draw.rect(screen,color,(x,y,fill,h),border_radius=h//2)

    def heading(label, x, y, note=None):
        text(label, x, y, WHITE, 17)
        if note:
            text(note, x, y+23, MUTED, 12)

    def metric(x,y,w,label,value,color=WHITE):
        box(x,y,w,65,INSET,EDGE)
        text(label,x+13,y+9,MUTED,12)
        text(value,x+13,y+27,color,24)

    def point(x, y):
        return (round(RADAR_X+x), round(RADAR_Y+y))

    def line(x1, y1, x2, y2, color=GRID, width=1):
        pygame.draw.line(screen, color, point(x1,y1), point(x2,y2), width)

    def circle(x, y, radius, color, width=1):
        pygame.draw.circle(screen, color, point(x,y), int(radius), width)

    def dashed(x1, y1, x2, y2, color):
        length = math.hypot(x2-x1, y2-y1)
        if length == 0:
            return
        for start in range(0, int(length), 8):
            a = start / length
            b = min(start+4, length) / length
            line(x1+(x2-x1)*a, y1+(y2-y1)*a,
                 x1+(x2-x1)*b, y1+(y2-y1)*b, color)

    # Draw the radar, runways, aircraft and conflict warnings.
    def draw_radar():
        radar = pygame.Rect(RADAR_X, RADAR_Y, W, H)
        screen.set_clip(radar)
        pygame.draw.rect(screen, RADAR_BG, radar)
        for x in range(0, W, 40):
            line(x, 0, x, H)
        for y in range(0, H, 40):
            line(0, y, W, y)
        for r in (75, 150, 225, 300):
            circle(380, 275, r, EDGE)
            text(str(r//75)+' R', RADAR_X+380+r-9, RADAR_Y+282, DIM, 10, 'right')
        line(380, 0, 380, H, EDGE)
        line(0, 275, W, 275, EDGE)
        for name, x, y in [('N',380,8), ('S',380,530), ('W',12,260), ('E',747,260)]:
            text(name, RADAR_X+x, RADAR_Y+y, MUTED, 12, 'center')

        # Draw the runway and the point where planes start their approach.
        x, y = point(*RUNWAY_START)
        runway = pygame.Rect(x, y-9, RUNWAY_END[0]-RUNWAY_START[0], 18)
        pygame.draw.rect(screen, '#35454a', runway)
        pygame.draw.rect(screen, WHITE, runway, 1)
        dashed(*RUNWAY_START, *RUNWAY_END, WHITE)
        dashed(*APPROACH, *RUNWAY_START, MUTED)
        circle(*APPROACH, 5, MUTED)
        text('APP', RADAR_X+APPROACH[0]-10, RADAR_Y+APPROACH[1]+12, MUTED, 11)
        text('09', x+4, y-22, MUTED, 11)
        text('27', runway.right-20, y-22, MUTED, 11)
        line(425, 285, 425, 350, EDGE, 5)
        gx, gy = point(*GATE)
        box(gx-23, gy-13, 46, 26, '#1b3028')
        text('GATE', gx, gy+17, MUTED, 11, 'center')
        text('ATC INTL', RADAR_X+445, RADAR_Y+305, MUTED, 12)

        # Draw the moving radar line and its fading trail.
        angle = game['elapsed'] * 0.6
        for i in range(24, -1, -1):
            a = angle-i*0.018
            tone = (17+int((24-i)*1.0), 40+int((24-i)*2.1), 39+int((24-i)*1.5))
            line(380,275,380+math.sin(a)*300,275-math.cos(a)*300,tone)
        line(380,275,380+math.sin(angle)*300,275-math.cos(angle)*300,'#459b78')
        conflicts = set()
        for pair in game['active_pairs']:
            for name in pair:
                conflicts.add(name)
        predicted = set()
        for pair in game['predicted']:
            for name in pair:
                predicted.add(name)
        for (a,b), seconds in game['predicted'].items():
            p, q = find_plane(game,a), find_plane(game,b)
            if p and q:
                dashed(p['x'],p['y'],q['x'],q['y'],AMBER)
                text(f'{seconds:.1f}s',RADAR_X+(p['x']+q['x'])/2,RADAR_Y+(p['y']+q['y'])/2,AMBER,11,'center')
        for plane in game['planes']:
            x, y = plane['x'], plane['y']
            if plane['status'] == 'arrival':
                color = GREEN
            else:
                color = BLUE
            if plane['name'] == selected or plane['fuel'] < 25:
                color = AMBER
            if plane['name'] in predicted:
                color = AMBER
                circle(x,y,23,AMBER,2)
            if plane['emergency']:
                color = RED
                circle(x,y,27,RED,1)
            if plane['name'] in conflicts:
                color = RED
                circle(x,y,19,RED,2)
            if plane['name'] == selected:
                circle(x,y,13,AMBER)
                if plane['hold']:
                    points = plane['hold'] + [plane['hold'][0]]
                    for a,b in zip(points,points[1:]):
                        dashed(*a,*b,MUTED)
            for i,(tx,ty) in enumerate(plane['trail']):
                circle(tx,ty,1 if i < len(plane['trail'])/2 else 2,'#315b53',0)
            a = math.radians(plane['heading'])
            if plane['status'] != 'waiting':
                dashed(x,y,x+math.sin(a)*32,y-math.cos(a)*32,color)
            # Rotate the plane shape so it faces the direction it is flying.
            silhouette = [(0,-10),(2,-3),(11,3),(11,5),(2,2),(2,7),(5,9),
                          (0,8),(-5,9),(-2,7),(-2,2),(-11,5),(-11,3),(-2,-3)]
            aircraft = []
            for u, v in silhouette:
                rotated_x = x + u*math.cos(a) - v*math.sin(a)
                rotated_y = y + u*math.sin(a) + v*math.cos(a)
                aircraft.append(point(rotated_x, rotated_y))
            pygame.draw.polygon(screen,color,aircraft)
            if x > W-145:
                side = 'right'
            else:
                side = 'left'
            lx = RADAR_X+x+(-12 if side=='right' else 12)
            label_w=126
            if side=='right':
                left = lx-label_w
            else:
                left = lx
            box(left-3,RADAR_Y+y-29,label_w+6,32,INSET,None)
            text(plane['name'] + (' !' if plane['emergency'] else ''),lx,RADAR_Y+y-28,color,13,side,True)
            text(f'{plane["altitude"]:05.0f} FT  {plane["speed"]:.0f} KT',lx,RADAR_Y+y-13,MUTED,11,side,True)
        if paused:
            box(RADAR_X+270,RADAR_Y+15,220,30,PANEL)
            text('SIMULATION PAUSED',RADAR_X+380,RADAR_Y+22,AMBER,14,'center')
        screen.set_clip(None)

    # Draw the flight list, aircraft controls and landing queue.
    def draw_panel():
        x=810
        box(x,88,446,326)
        heading('Flight strips',x+16,102)
        text(f'{len(game["planes"]):02d} ACTIVE',x+430,105,GREEN,12,'right',True)
        text('CALLSIGN',x+25,137,MUTED,11)
        text('STATUS',x+128,137,MUTED,11)
        text('ALTITUDE',x+240,137,MUTED,11)
        text('FUEL',x+350,137,MUTED,11)
        for i,p in enumerate(game['planes']):
            y=154+i*30
            active=p['name']==selected
            rect=box(x+12,y,422,27,'#203b3b' if active else INSET,GREEN if active else None)
            flight_rows.append((rect,p['name']))
            if p['hold']:
                status = 'HOLD'
            else:
                status = p['status'].upper()
            if p['emergency']:
                status='LOW FUEL' if p['emergency']=='low fuel' else 'MEDICAL'
            alert = bool(p['emergency'])
            for pair in game['active_pairs']:
                if p['name'] in pair:
                    alert = True
                    break
            predicted_alert = False
            for pair in game['predicted']:
                if p['name'] in pair:
                    predicted_alert = True
                    break
            if alert:
                color = RED
            elif p['fuel'] < 25 or predicted_alert:
                color = AMBER
            elif p['status'] != 'arrival':
                color = BLUE
            else:
                color = GREEN
            pygame.draw.circle(screen,color,(x+23,y+13),3)
            text(p['name'],x+33,y+5,WHITE,13,fixed=True)
            text(status,x+128,y+5,color,12)
            text(f'{p["altitude"]:.0f} ft',x+240,y+5,WHITE,12,fixed=True)
            text(f'{p["fuel"]:.0f}%',x+420,y+4,color,11,'right',True)
            bar(x+350,y+18,70,4,p['fuel']/100,color)
        if not game['planes']:
            text('Waiting for aircraft...',x+223,230,MUTED,16,'center')
        box(x,424,446,283)
        heading('Aircraft commands',x+16,437)
        p=find_plane(game,selected)
        manual=p is not None and p['status']=='arrival'
        if p:
            text(p['name'],x+16,465,GREEN,22,fixed=True)
            if p['hold']:
                status = 'HOLDING'
            else:
                status = p['status'].upper()
            text(status,x+430,469,AMBER,12,'right')
            if p['emergency']:
                info = 'EMERGENCY / '+p['emergency'].upper()
            else:
                info = f'Fuel {p["fuel"]:.0f}%  /  Wait {p["wait"]:.0f}s'
            text(info,x+16,493,RED if p['emergency'] else MUTED,13)
        else:
            text('Select an aircraft on the radar or flight list.',x+16,472,MUTED,14)
        for i,(label,key,amount,unit) in enumerate((('Heading','heading',15,'°'),('Altitude','altitude',1000,' ft'),('Speed','speed',20,' kt'))):
            y=518+i*34
            if p:
                value = f'{p[key]:.0f} > {p["target_"+key]:.0f}{unit}'
            else:
                value = '—'
            text(label,x+16,y+5,MUTED,13)
            text(value,x+104,y+5,WHITE,13,fixed=True)
            button('−'+str(amount),x+286,y,66,29,('command',key,-amount),manual)
            button('+'+str(amount),x+358,y,72,29,('command',key,amount),manual)
        can_clear=p is not None and p['status'] in ('arrival','waiting')
        if p and p['status']=='waiting':
            label = 'Clear for takeoff'
        else:
            label = 'Clear for landing'
        button(label,x+16,624,414,33,('clear',),can_clear,True)
        button('Cancel approach',x+16,665,202,30,('cancel',),bool(p and p['status']=='landing' and p['stage']==0))
        button('Resume flight' if p and p['hold'] else 'Hold',x+228,665,202,30,('hold',),manual)
        box(x,717,446,163)
        heading('Priority queue',x+16,729)
        text('INSERTION SORT',x+430,733,MUTED,11,'right')
        queue=priority_queue(game)
        for i,p in enumerate(queue[:3]):
            y=758+i*24
            text(f'{i+1:02d}',x+16,y,MUTED,12,fixed=True)
            text(p['name'],x+48,y,RED if p['emergency'] else WHITE,13,fixed=True)
            text('EMERGENCY' if p['emergency'] else f'{p["wait"]:.0f}s waiting',x+160,y,RED if p['emergency'] else MUTED,12)
            text(f'{p["fuel"]:.0f}% fuel',x+430,y,AMBER if p['fuel']<25 else WHITE,13,'right')
        if not queue:
            text('No arrivals waiting.',x+16,765,MUTED,13)
        button('Sort: lowest fuel' if game['order']=='fuel' else 'Sort: longest wait',x+16,839,414,30,('sort',))

    def menu_art():
        # Draw the radar decoration on the main menu.
        cx,cy=1040,135
        for r in (80,160,240,320):
            pygame.draw.circle(screen,'#1b343b',(cx,cy),r,1)
        pygame.draw.line(screen,'#1b343b',(cx-320,cy),(cx+320,cy))
        pygame.draw.line(screen,'#1b343b',(cx,cy-320),(cx,cy+320))
        pygame.draw.line(screen,'#39685b',(cx,cy),(cx-210,cy+240),2)
        for x,y in [(914,194),(1116,84),(1198,246),(1030,312)]:
            pygame.draw.circle(screen,GREEN,(x,y),3)
            pygame.draw.circle(screen,'#39685b',(x,y),10,1)

    def page_header(label,sub):
        text('AIR TRAFFIC CONTROL',40,28,GREEN,16,fixed=True)
        text(label,40,72,WHITE,40)
        text(sub,42,124,MUTED,17)
        pygame.draw.line(screen,EDGE,(40,164),(1240,164))

    # Draw the main menu and difficulty options.
    def draw_menu():
        menu_art()
        text('Air Traffic Control',58,55,WHITE,76)
        text('INTERACTIVE AIRSPACE SIMULATOR',64,151,GREEN,20,fixed=True)
        text('Your airspace. Your decisions.',64,196,WHITE,28)
        text('Guide arrivals and departures, manage the runway, and keep aircraft separated.',64,237,MUTED,17)
        text('01 / SELECT YOUR SHIFT',64,302,GREEN,14,fixed=True)
        descriptions={'Easy':('Light traffic','Slow fuel consumption'), 'Normal':('Moderate traffic','Standard fuel consumption'), 'Hard':('Heavy traffic','Fast fuel consumption')}
        for i,level in enumerate(DIFFICULTIES):
            x=64+i*386
            active=level==difficulty
            box(x,334,368,215,'#18302f' if active else PANEL,GREEN if active else EDGE)
            text(f'0{i+1}',x+20,351,GREEN if active else MUTED,14,fixed=True)
            text(level,x+20,379,WHITE,32)
            for j,detail in enumerate(descriptions[level]):
                text(detail,x+20,426+j*21,MUTED,15)
            text(f'{DIFFICULTIES[level]["goal"]} operations',x+20,485,GREEN,16)
            for j in range(3):
                pygame.draw.rect(screen,GREEN if j<=i else EDGE,(x+279+j*19,359,12,14+j*7),border_radius=3)
            button('Selected' if active else 'Select',x+234,486,114,40,('difficulty',level),True,active)
        box(64,577,1152,91,INSET,EDGE)
        metric(79,590,250,'SHIFT DURATION','03:00',GREEN)
        text('Mission',352,594,WHITE,18)
        text('Land and depart aircraft safely. Earn points and improve your record.',352,622,MUTED,16)
        button('Start shift  >',64,697,368,58,('start',),True,True)
        button('Tutorial / training',450,697,368,58,('tutorial',0))
        button('High scores',836,697,380,58,('leaderboard',))
        text('RADAR SIMULATOR',64,841,MUTED,12,fixed=True)
        text('Fictional airport • Educational simulation',1216,841,MUTED,13,'right')

    # Show the best saved scores for the selected difficulty.
    def draw_leaderboard():
        page_header('High scores','Your top five completed shifts, ranked by difficulty.')
        for i,level in enumerate(DIFFICULTIES):
            button(level,40+i*202,190,190,42,('board_level',level),True,level==board_level)
        box(40,252,1200,478)
        columns=[('RANK',68),('SCORE',210),('OPERATIONS',430),('ALERTS',650),('DATE',870)]
        for label,x in columns:
            text(label,x,274,MUTED,13,fixed=True)
        rows=leaderboard[board_level]
        for i in range(5):
            y=309+i*75
            box(56,y,1168,62,'#203b3b' if i==0 and rows else INSET,None)
            text(f'{i+1:02d}',68,y+17,GREEN if i==0 and rows else MUTED,22,fixed=True)
            if i<len(rows):
                row=rows[i]
                for value,x in [(row['score'],210),(row['handled'],430),(row['alerts'],650),(row['date'][:16],870)]:
                    text(value,x,y+18,WHITE,18)
            else:
                text('—',210,y+18,DIM,18)
        if not rows:
            text('No completed shifts yet. Play a shift to set your first record.',640,699,MUTED,14,'center')
        button('Back to menu',40,766,250,48,('menu',))

    # Show the score and flight statistics at the end of the shift.
    def draw_results():
        page_header('Shift complete',game['difficulty']+' difficulty  /  Time limit reached')
        box(40,191,458,476)
        text('FINAL SCORE',64,218,MUTED,14,fixed=True)
        text(game['score'],64,256,GREEN,76)
        if rank:
            message = f'Leaderboard rank #{rank}'
        else:
            message = 'Outside the top five'
        if not saved:
            message='Could not save scores to disk.'
        text(message,64,356,AMBER,18)
        handled=game['landed']+game['departed']; goal=game['rules']['goal']
        text('Operations objective',64,428,WHITE,18)
        text(f'{handled} / {goal} aircraft',64,462,GREEN,28)
        bar(64,512,410,10,handled/goal)
        text('Goal complete' if handled>=goal else 'Goal not met',64,537,MUTED,16)
        box(516,191,724,476)
        heading('Performance breakdown',540,217)
        stats=[('Safe landings',game['landed'],GREEN),('Safe departures',game['departed'],BLUE),('Conflict alerts',game['alerts'],AMBER),('Missed aircraft',game['missed'],RED)]
        for i,(label,value,color) in enumerate(stats):
            metric(540+(i%2)*342,262+(i//2)*92,324,label,value,color)
        text('Emergencies resolved',540,485,MUTED,16)
        text(f'{game["emergencies_handled"]} / {game["emergencies"]}',1216,485,WHITE,22,'right')
        bar(540,534,676,9,game['emergencies_handled']/max(1,game['emergencies']))
        button('Play again',40,702,380,55,('start',),True,True)
        button('High scores',438,702,380,55,('leaderboard',))
        button('Main menu',836,702,404,55,('menu',))

    # Choose which screen to draw based on the current page.
    def draw():
        buttons.clear(); flight_rows.clear()
        screen.blit(backdrop,(0,0))
        if page=='menu':
            draw_menu()
            return
        if page=='leaderboard':
            draw_leaderboard()
            return
        if page=='results':
            draw_results()
            return
        text('Air Traffic Control',30,15,WHITE,28)
        text('TRAINING / '+str(lesson+1) if game['tutorial'] else 'SHIFT / '+game['difficulty'].upper(),32,54,GREEN,12,fixed=True)
        remaining=math.ceil(remaining_time(game))
        metric(310,12,174,'TIME REMAINING','Practice' if game['tutorial'] else f'{remaining//60:02d}:{remaining%60:02d}',RED if remaining<=30 and not game['tutorial'] else GREEN)
        metric(496,12,140,'SCORE',game['score'])
        metric(648,12,140,'ALERTS',game['alerts'],AMBER if game['alerts'] else WHITE)
        metric(810,12,204,'RUNWAY',game['runway'] or 'Available',AMBER if game['runway'] else GREEN)
        metric(1026,12,230,'SHIFT STATUS','Paused' if paused else 'Live',AMBER if paused else GREEN)
        box(24,88,772,619)
        heading('Sector radar',36,99)
        text('SECTOR 01  /  ATC INTL',782,103,MUTED,12,'right',True)
        if not game['tutorial']:
            bar(323,70,148,3,remaining/game['rules']['time'],RED if remaining<=30 else GREEN)
        draw_radar()
        for i,(label,color) in enumerate([('Arrival',GREEN),('Cleared',BLUE),('Selected / prediction',AMBER),('Conflict / emergency',RED)]):
            x=40+i*177
            pygame.draw.circle(screen,color,(x,691),4)
            text(label,x+11,683,MUTED,12)
        draw_panel()
        button('Start / Resume' if paused else 'Pause',24,717,170,35,('pause',),True,True)
        button(f'{rate}x speed',202,717,107,35,('rate',))
        button('Reset',317,717,96,35,('reset',))
        button('Menu',421,717,96,35,('menu',))
        text('SPACE to pause',786,727,MUTED,12,'right')
        box(24,762,772,118)
        if game['tutorial']:
            name,instructions=LESSONS[lesson]
            text(f'LESSON {lesson+1}/{len(LESSONS)}  /  {name}',38,772,GREEN,15)
            for i,instruction in enumerate(instructions):
                text(instruction,38,799+i*18,WHITE,13)
            done=objective_met(game,lesson); failed=objective_failed(game,lesson)
            if failed:
                text('Try again: objective not met.',38,846,RED,13)
                button('Retry lesson',609,839,172,30,('tutorial',lesson),True,True)
            elif done:
                text('Objective complete!',38,846,GREEN,14)
                button('Next lesson' if lesson+1<len(LESSONS) else 'Finish training',609,839,172,30,('tutorial',lesson+1) if lesson+1<len(LESSONS) else ('menu',),True,True)
            else:
                text('Complete the objective to continue.',38,846,MUTED,12)
                button('Retry lesson',609,839,172,30,('tutorial',lesson))
            return
        handled=game['landed']+game['departed']; goal=game['rules']['goal']
        text(f'LANDED {game["landed"]}   DEPARTED {game["departed"]}   MISSED {game["missed"]}   GOAL {handled}/{goal}',38,772,WHITE,13,fixed=True)
        bar(621,780,160,5,handled/goal)
        if game['predicted']:
            # Find the warning that will happen first.
            seconds = float('inf')
            for pair_names, warning_time in game['predicted'].items():
                if warning_time < seconds:
                    pair = pair_names
                    seconds = warning_time
            text(f'PREDICTED CONFLICT  /  {pair[0]} – {pair[1]} in ~{seconds:.1f}s',38,797,AMBER,14)
        else:
            text('PREDICTIVE RADAR  /  No conflict forecast in the next 8s',38,797,GREEN,13)
        emergencies = []
        for plane in game['planes']:
            if plane['emergency']:
                emergencies.append(plane)
        if emergencies:
            p=emergencies[0]
            text(f'EMERGENCY  /  {p["name"]} · {p["emergency"].upper()} · {p["fuel"]:.0f}% fuel',38,820,RED,14)
        else:
            text(f'Emergencies resolved: {game["emergencies_handled"]}/{game["emergencies"]}',38,820,MUTED,12)
        if game['messages']:
            text(game['messages'][-1],38,850,MUTED,12)

    # Check what the player clicked and run the matching action.
    def click(pos):
        # These variables belong to run(), so nonlocal lets this function change them.
        nonlocal selected, paused, rate, game, page, difficulty, board_level, leaderboard, lesson
        for rect, action in buttons:
            if not rect.collidepoint(pos):
                continue
            kind=action[0]
            p=find_plane(game,selected)
            if kind=='difficulty':
                difficulty=action[1]
            elif kind=='board_level':
                board_level=action[1]
            elif kind=='leaderboard':
                board_level=difficulty
                page='leaderboard'
            elif kind=='menu':
                page='menu'
                paused=True
            elif kind=='tutorial':
                lesson=action[1]
                game=new_lesson(lesson)
                selected,paused,rate=None,True,1
                page='game'
            elif kind=='start':
                game=new_game(difficulty)
                selected,paused,rate='VX101',True,1
                page='game'
            elif kind=='pause':
                paused=not paused
            elif kind == 'rate':
                if rate == 1:
                    rate = 2
                else:
                    rate = 1
            elif kind=='reset':
                if game['tutorial']:
                    game = new_lesson(lesson)
                else:
                    game = new_game(difficulty)
                selected,paused,rate=None,True,1
            elif kind=='command':
                change_command(p,action[1],action[2])
                if game['tutorial'] and p and p['status']=='arrival':
                    game.setdefault('practice_commands',set()).add(action[1])
            elif kind=='clear':
                clearance(game,p)
            elif kind=='cancel':
                cancel_clearance(game,p)
            elif kind=='hold':
                toggle_hold(game,p)
            elif kind == 'sort':
                if game['order'] == 'fuel':
                    game['order'] = 'wait'
                else:
                    game['order'] = 'fuel'
            if page=='game' and kind in ('command','clear','cancel','hold','start','reset'):
                refresh_predictions(game)
            return
        if page != 'game':
            return
        for rect,name in flight_rows:
            if rect.collidepoint(pos):
                selected=name
                return
        x,y=pos[0]-RADAR_X,pos[1]-RADAR_Y
        if 0<=x<=W and 0<=y<=H:
            best=22
            for p in game['planes']:
                d=distance(x,y,p['x'],p['y'])
                if d<best:
                    best,selected=d,p['name']

    def viewport():
        # Resize the game without stretching the radar.
        w,h=window.get_size()
        scale=min(w/WIDTH,h/HEIGHT)
        sw,sh=max(1,round(WIDTH*scale)),max(1,round(HEIGHT*scale))
        return pygame.Rect((w-sw)//2,(h-sh)//2,sw,sh)

    # Convert a mouse position to the original game coordinates after resizing.
    def logical(pos):
        area=viewport()
        return ((pos[0]-area.x)*WIDTH/area.w,(pos[1]-area.y)*HEIGHT/area.h)

    draw()
    # Main loop: read input, update the planes and redraw the game.
    while running:
        # Get the time since the last frame in seconds (up to 0.1 seconds).
        dt=min(clock.tick(60)/1000,0.1)
        mouse=logical(pygame.mouse.get_pos())
        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                running=False
            elif event.type==pygame.VIDEORESIZE:
                window=pygame.display.set_mode((max(640,event.w),max(440,event.h)),pygame.RESIZABLE)
            elif event.type==pygame.KEYDOWN:
                if event.key==pygame.K_ESCAPE:
                    running=False
                elif event.key==pygame.K_SPACE and page=='game':
                    paused=not paused
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                click(logical(event.pos))
                draw()  # Update the buttons after a click, even when paused.
        # Only move planes and advance the timer when the game is running.
        if page=='game' and not paused:
            for _ in range(rate):
                step_game(game,dt)
            if game['tutorial'] and (objective_met(game,lesson) or objective_failed(game,lesson)):
                paused=True
            if game['finished']:
                leaderboard,rank,saved=save_result(game)
                page='results'
                paused=True
        if game['tutorial'] and (objective_met(game,lesson) or objective_failed(game,lesson)):
            paused=True
        if find_plane(game,selected) is None and not game['tutorial']:
            if game['planes']:
                selected = game['planes'][0]['name']
            else:
                selected = None
        draw()
        area=viewport()
        window.fill('#050a0d')
        window.blit(pygame.transform.smoothscale(screen,area.size),area.topleft)
        pygame.display.flip()
    pygame.quit()




run()
