from pathlib import Path
for rel in [
 "ClearMic-Android/app/src/main/java/com/clearmic/app/audio/RecordingRepository.kt",
 "ClearMic-Android/app/src/main/java/com/clearmic/app/ui/ClearMicViewModel.kt",
 "ClearMic-Android/app/src/main/java/com/clearmic/app/ui/ClearMicApp.kt",
 "ClearMic-Android/app/src/main/AndroidManifest.xml",
 "ClearMic-Android/app/build.gradle.kts",
]:
 p=Path(rel)
 print("\\n===== "+rel+" =====")
 if not p.exists():
  print("MISSING")
  continue
 lines=p.read_text(encoding="utf-8").splitlines()
 keys=("saveDraftAsPermanent","saveDraft","SavedRecording","saveVoice","saveKaraoke","voiceRecordings","karaokeRecordings","RecordingRepository","onSave","Save","recordingTo","statusAnnouncement")
 selected=set()
 for i,line in enumerate(lines):
  if any(k.lower() in line.lower() for k in keys):
   selected.update(range(max(0,i-5),min(len(lines),i+9)))
 if rel.endswith("RecordingRepository.kt"):
  selected.update(range(min(len(lines),180)))
 if rel.endswith("AndroidManifest.xml") or rel.endswith("build.gradle.kts"):
  selected.update(range(min(len(lines),120)))
 for i in sorted(selected):
  print(f"{i+1}: {lines[i]}")
