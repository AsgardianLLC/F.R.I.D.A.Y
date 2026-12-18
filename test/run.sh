#!/bin/bash
# Runs on the virtual phone: her icon first, then the side button from a Settings screen.
P=com.asgardian.friday.test
OUT=$PWD/results; mkdir -p $OUT
python3 test/pretend.py main $OUT > $OUT/pretend.log 2>&1 &
adb reverse tcp:47997 tcp:47997
adb install -g app/build/outputs/apk/debug/app-debug.apk
shot() { adb exec-out screencap -p > $OUT/$1.png; }
adb logcat -c
adb shell am start -n $P/com.asgardian.friday.MainActivity; sleep 12; shot 1_opened
adb shell input keyevent HOME
echo "--- can she be picked as the assistant?" | tee $OUT/checks.txt
adb shell cmd role add-role-holder --user 0 android.app.role.ASSISTANT $P 2>&1 | tee -a $OUT/checks.txt
sleep 3
{ adb shell cmd role get-role-holders --user 0 android.app.role.ASSISTANT
  adb shell settings get secure voice_interaction_service; } | tee -a $OUT/checks.txt
adb shell am start -a android.settings.WIFI_SETTINGS; sleep 5; shot 2_before
echo "--- hold the side button" >> $OUT/pretend.log
adb shell cmd voiceinteraction show 2>&1 | tee -a $OUT/checks.txt
sleep 3; shot 3_panel; sleep 4; shot 4_answer
adb shell dumpsys activity activities | grep -E "topResumed" | tee -a $OUT/checks.txt
adb shell input tap 300 200; sleep 2; shot 5_closed
adb shell dumpsys activity activities | grep -E "topResumed" | tee -a $OUT/checks.txt
adb shell am start -n $P/com.asgardian.friday.MainActivity; sleep 5; shot 6_as_assistant
adb logcat -d | grep -iE "AndroidRuntime|FATAL|VoiceInteraction|asgardian|chromium.*console" | tail -80 > $OUT/log.txt
exit 0
