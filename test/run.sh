#!/bin/bash
# Runs on the virtual phone: her icon first, then the side button from a Settings screen.
P=com.asgardian.friday.test
OUT=$PWD/results; mkdir -p $OUT
python3 test/pretend.py main $OUT > $OUT/pretend.log 2>&1 &
adb reverse tcp:47997 tcp:47997
adb install -g app/build/outputs/apk/debug/app-debug.apk
shot() { adb exec-out screencap -p > $OUT/$1.png; }
adb logcat -c
adb shell settings put global device_provisioned 1; adb shell settings put secure user_setup_complete 1
adb shell am start -n $P/com.asgardian.friday.MainActivity; sleep 12; shot 1_opened
echo "--- update bar" | tee -a $OUT/checks.txt
adb shell input tap 540 190; sleep 4; shot 1b_update_tapped
adb shell appops set $P REQUEST_INSTALL_PACKAGES allow; adb shell input keyevent BACK; sleep 2; adb shell input tap 540 190; sleep 6; shot 1c_update_again
adb shell dumpsys activity activities | grep -E "topResumed" | tee -a $OUT/checks.txt
adb shell am start -n $P/com.asgardian.friday.MainActivity; sleep 3
adb shell input keyevent HOME
echo "--- can she be picked as the assistant?" | tee $OUT/checks.txt
adb shell cmd role add-role-holder --user 0 android.app.role.ASSISTANT $P 2>&1 | tee -a $OUT/checks.txt
sleep 3
{ adb shell cmd role get-role-holders --user 0 android.app.role.ASSISTANT
  adb shell settings get secure voice_interaction_service; } | tee -a $OUT/checks.txt
adb shell am start -a android.settings.WIFI_SETTINGS; sleep 5; shot 2_before
echo "--- hold the side button" >> $OUT/pretend.log
adb shell input keyevent KEYCODE_ASSIST 2>&1 | tee -a $OUT/checks.txt
sleep 7; shot 3_panel; sleep 14; shot 4_answer
adb shell dumpsys activity activities | grep -E "topResumed" | tee -a $OUT/checks.txt
adb shell input tap 300 200; sleep 2; shot 5_closed
adb shell dumpsys activity activities | grep -E "topResumed" | tee -a $OUT/checks.txt
adb shell am start -n $P/com.asgardian.friday.MainActivity; sleep 5; shot 6_as_assistant
# With Android's "Use screenshot" switched off she still has to open.
adb shell settings put secure assist_screenshot_enabled 0
adb shell input keyevent HOME; sleep 2
echo "--- side button, screenshots off" >> $OUT/pretend.log
adb shell input keyevent KEYCODE_ASSIST; sleep 18; shot 7_no_screenshot
curl -s localhost:47997/wall; adb shell am force-stop $P
adb shell am start -n $P/com.asgardian.friday.MainActivity; sleep 30; shot 8_sign_in
echo "--- her ears, with the app closed" | tee -a $OUT/checks.txt
adb shell dumpsys deviceidle whitelist +$P >/dev/null
adb shell am force-stop $P; curl -s localhost:47997/unwall
adb shell am start -n $P/com.asgardian.friday.MainActivity --ez listen true; sleep 25; shot 9_switch
adb shell input keyevent HOME; sleep 2
adb shell dumpsys activity services $P | grep -E "ServiceRecord|isForeground" | tee -a $OUT/checks.txt
adb shell cmd statusbar expand-notifications; sleep 2; shot 10_notification; adb shell cmd statusbar collapse
hear() { adb shell am broadcast -a com.asgardian.friday.HEAR -n $P/com.asgardian.friday.TestEars --es file $1 >/dev/null; sleep ${2:-6}; }
echo "--- things that should NOT set her off" >> $OUT/pretend.log
for f in remote.wav working_friday.wav cant_on_friday.wav friday_alone.wav; do hear $f 7; done
shot 11_still_closed
hear where_are_you.wav 4; shot 12_ringing
adb shell am broadcast -a com.asgardian.friday.HEAR -n $P/com.asgardian.friday.TestEars --ez found true >/dev/null; sleep 2
hear wheres_my_phone_noisy.wav 3; adb shell input keyevent KEYCODE_WAKEUP; sleep 2
hear where_are_you_woman_noisy.wav 3; adb shell am broadcast -a com.asgardian.friday.HEAR -n $P/com.asgardian.friday.TestEars --ez found true >/dev/null
adb shell am start -a android.settings.WIFI_SETTINGS; sleep 4
echo "--- Friday, what's the weather outside?" >> $OUT/pretend.log
hear friday_weather_noisy.wav 14; shot 13_asked_while_closed
adb shell dumpsys activity activities | grep -E "topResumed" | tee -a $OUT/checks.txt
adb shell input keyevent HOME; sleep 3
echo "--- Friday, I need you to open this." >> $OUT/pretend.log
hear friday_open_this.wav 14; shot 14_second_request
adb shell input keyevent HOME; sleep 3
adb shell dumpsys activity services $P | grep -cE "Listen" | sed 's/^/still listening: /' | tee -a $OUT/checks.txt
adb logcat -d -s FridayTest:* Friday:* | tee $OUT/ears.txt | tail -40
adb logcat -d | grep -iE "AndroidRuntime|FATAL|VoiceInteraction|VoiceInput|chromium.*console|Assist" | grep -v AppsFilter | tail -80 > $OUT/log.txt
exit 0
