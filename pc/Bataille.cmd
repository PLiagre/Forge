@echo off
chcp 65001 >nul
rem Ouvre le dernier build du jeu sur un champ de bataille d'essai : deux armées face à face, la vôtre attend vos ordres.
rem Sans rien, 1 500 hommes contre 1 400 ; « Bataille.cmd 900,2000,defenseur » en choisit d'autres.
rem Le monde ainsi ouvert ne sert qu'à l'essai : ce n'est pas la partie de la carte.
if "%~1"=="" (call "%~dp0Jouer.cmd" --bataille) else (call "%~dp0Jouer.cmd" --bataille "%~1")
