@echo off
chcp 65001 >nul
rem Ouvre la fenêtre de disponibilité du PC pour la chaîne : charge du processeur,
rem interrupteur PC_ACTIF (la variable GitHub que lisent la chaîne ville et le build
rem de nuit), mode discret (priorité basse) et services des runners du PC.
set "PANNEAU=%~dp0disponibilite.py"
start "" pyw "%PANNEAU%"
