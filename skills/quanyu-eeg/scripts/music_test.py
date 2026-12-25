"""Example batch contract for the music application."""
import sys,json
report=[]
for case in json.load(sys.stdin):
    bpm=round(120-65*case['bands'][2])
    report.append(dict(ok=55<=bpm<=120,bpm=bpm,prediction=case['prediction']))
json.dump(report,sys.stdout)
