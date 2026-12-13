# Air Traffic Control

**CISC-121 | Queen's University**

## Demo Video

Watch the project demonstration: https://youtu.be/IrrrKcjyrXk
## Project Description

Air Traffic Control is an interactive game made using Python and Pygame. The player takes the role of an air traffic controller and has to manage planes arriving at and leaving an airport. The goal is to safely land and depart as many planes as possible in three minutes while avoiding conflicts and managing fuel. The game demonstrates how sorting, searching and decision-making can be used in a simulation.

## Screenshots
<img width="1277" height="896" alt="image" src="https://github.com/user-attachments/assets/c72ee7a5-c58d-4ba4-b7c2-098a3f121665" />
<img width="1264" height="896" alt="image" src="https://github.com/user-attachments/assets/ecaad99a-6e9a-450e-be9f-5b339a313ded" />


## Features

- Interactive radar with moving aircraft and flight information.
- Controls for heading, altitude and speed.
- Landing, takeoff and holding patterns.
- Three difficulty levels with a three-minute timer.
- Collision warnings that look up to eight seconds ahead.
- Random low-fuel and medical emergencies.
- Priority queue that sorts planes by fuel or waiting time, with emergencies first.
- Tutorial mode with five lessons.
- Saved high scores for each difficulty level.

## Technologies Used

- Python 3
- Pygame for the graphical interface and player input
- JSON for saving high scores
- Python's math and random modules for aircraft movement and new traffic

## Installation and Running the Application

### Prerequisites

- Python 3
- Pygame

### Step 1: Download the project

On GitHub, click **Code > Download ZIP**, extract the folder and open it in VS Code or a terminal. Make sure the Python file is named `AirTrafficControl.py`.

### Step 2: Install Pygame

```bash
python3 -m pip install pygame
```

### Step 3: Run the application

```bash
python3 AirTrafficControl.py
```


The game saves the top five scores for each difficulty in `high_scores.json`. This file is created automatically after a completed shift.

## How to Play

1. Select a difficulty and click Start Shift.
2. Click a plane on the radar or in the flight list.
3. Use the + and - buttons to change its heading, altitude or speed.
4. Clear planes for landing or takeoff when the runway is available. Use Hold to keep a plane waiting in the air.
5. Click Start / Resume to begin. Press Space to pause or resume, or use the speed button to switch between 1x and 2x speed.
6. Watch the fuel levels and conflict warnings. Try to complete as many flights as possible before time runs out. Press Esc to exit the game.

| Event | Points |
|---|---:|
| Successful landing or departure | +100 |
| New aircraft conflict | -40 |
| Plane runs out of fuel or leaves the sector without clearance | -75 |

## Lessons Learned

This project helped me see how concepts from CISC 121 can be used in an interactive game. Lists and dictionaries store the aircraft information, linear search finds individual planes, and insertion sort decides which planes appear first in the priority queue. The project also uses loops and trigonometry to update aircraft positions.

One issue with the earlier version was that Easy mode lasted 130 seconds even though the menu displayed three minutes. This was fixed by changing the Easy mode timer to 180 seconds.

### Example Test Cases

The following checks were run on the games graphical interface.

| Test Case | Expected Result | Final Status |
|---|---|---|
| Clear two planes for landing | Only one plane reserves the runway | Pass |
| Sort planes by fuel | Lowest-fuel arrival is first | Pass |
| Change altitude in a predicted conflict | Warning disappears when the conflict is avoided | Pass |
| Check the timer on each difficulty | All three shifts last 180 seconds | Pass |
| Save a completed shift | Score can be loaded again | Pass |

## Opportunities

In the future, I would like to add:

- More airports and multiple runways.
- Weather conditions that affect aircraft movement.
- More types of emergencies.
- Sound effects and radio communications.

## Wins

One of the main successes of the project is the predictive warning system because it gives the player a chance to prevent conflicts before they happen. Another is the tutorial mode, which makes the game easier for new players to understand.
(This was the hardest part to code)

The priority queue also connects a sorting algorithm from class to a practical use in the game.

## Acknowledgements

 Pygame was used to create the graphical interface.
