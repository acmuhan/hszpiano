import pyautogui
import time

# 给你时间切换到弹琴程序窗口
time.sleep(5)

song = [
    ("1",0.4),
    ("1",0.4),
    ("5",0.4),
    ("5",0.4),
    ("6",0.4),
    ("6",0.4),
    ("5",0.8)
]

for note,duration in song:
    pyautogui.press(note)
    time.sleep(duration)