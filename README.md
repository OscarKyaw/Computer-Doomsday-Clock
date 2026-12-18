# Computer-Doomsday-Clock
A Windows-exclusive Python-based automated monitor for computer health metrics, writes data to a CSV with log file, each day is its own file and new data gets appended to the day's files.

REQUIRES LIBREHARDWAREMONITOR FOR MOST METRICS, WILL STILL WORK WITHOUT IT BUT I WON'T RECOMMEND IT
REQUIRES psutil, Windows-Toasts AND requests MODULES FROM PYTHON TO RUN

Comes with config file to be kept in same folder as py, field_names controls what columns are included in the CSV, sensors_to_find controls what sensors are collected by the program from LHM based on the "Type" and "Text" of the desired hardware sensors, and thresholds to control what's considered a warning or critical threshold for chosen sensors.

In Windows Task Scheduler for setup:
General:
Name = give a name
Security options = Run only when user is logged on
Configure for = Windows 10

Triggers:
Press New
Begin the task = At log on
Specific User = your user
Delay task for = 1 minute
Repeat task every = your interval
For a duration of = Indefininitely

Actions:
Press New
Action = Start a program
Program/script = your pythonw.exe file path
Add arguments = ComputerDoomsdayClock.py file path
Start in = filepath of folder ComputerDoomsdayClock.py is in

Conditions:
"Start the task only if the computer is idle for" is unchecked
"Start the task only if the computer is on AC power" is unchecked

Settings:
"Allow task to be run on demand" is checked
"Run task as soon as possible after a scheduled start is missed" is checked
"Do no start a new instance" rule is selected under "If the task is already running"

Press OK, now it will start running as configured the next time you log in.

One time setup to make sure program works properly, but afterwards it works perfectly fine on its own.
