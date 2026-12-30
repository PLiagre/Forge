using System;
using Forge.Pont;
using UnityEngine.InputSystem;

namespace Forge.Interface
{
    // Les touches du temps, les mêmes sur la carte et dans la ville : Espace arrête ou relance, + accélère, − ralentit. Un clavier français écrit son − sur la touche du 6 : on le cherche là où le
    // clavier du joueur le porte.
    public static class TouchesDuTemps
    {
        // Ce qui retient les jours du monde prend ces touches, et y mène au lieu de régler un temps qui n'avance pas. Rend faux quand rien ne le retient.
        public static Func<bool> Detour;
        public static void Ecouter(Keyboard k, HorlogeDeCarte horloge)
        {
            bool bascule = k.spaceKey.wasPressedThisFrame, plus = k.numpadPlusKey.wasPressedThisFrame || k.equalsKey.wasPressedThisFrame, moins = k.numpadMinusKey.wasPressedThisFrame || k.minusKey.wasPressedThisFrame || k.FindKeyOnCurrentKeyboardLayout("-")?.wasPressedThisFrame == true;
            if (!bascule && !plus && !moins || Detour?.Invoke() == true) return; if (bascule) horloge.Basculer(); if (plus) horloge.Accelerer(); if (moins) horloge.Ralentir();
        }
    }
}
