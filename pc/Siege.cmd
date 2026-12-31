@echo off
chcp 65001 >nul
rem Ouvre le dernier build du jeu dans les murs de Chambéry, le matin d'un assaut : la garnison attend vos ordres.
rem Sans rien, 2 450 hommes assiègent la ville depuis 16 jours et 2 300 la défendent. « Siege.cmd 2450,20,defenseur,2300 »
rem la trouve quatre jours plus tard, avec un mur de moins ; « Siege.cmd 3200,19,assaillant » vous met devant Lyon.
rem Le monde ainsi ouvert ne sert qu'à l'essai : ce n'est pas la partie de la carte.
if "%~1"=="" (call "%~dp0Jouer.cmd" --siege) else (call "%~dp0Jouer.cmd" --siege "%~1")
