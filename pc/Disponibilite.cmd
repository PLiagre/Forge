@echo off
chcp 65001 >nul
rem Ouvre la fenêtre des chaînes et du PC : arrêter ou relancer chaque chaîne, ou toutes
rem (les variables GitHub VPS_ACTIF et PC_ACTIF), charge du processeur, mode discret
rem (priorité basse) et services des runners du PC.
set "PANNEAU=%~dp0disponibilite.py"
start "" pyw "%PANNEAU%"
