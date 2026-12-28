using Forge.Pont;
using UnityEngine.InputSystem;

namespace Forge.Interface
{
    // Les touches du temps, les mêmes sur la carte et dans la ville : Espace arrête ou relance, + accélère, − ralentit. Un clavier français écrit son − sur la touche du 6 : on le cherche là où le
    // clavier du joueur le porte.
    public static class TouchesDuTemps
    {
        public static void Ecouter(Keyboard k, HorlogeDeCarte horloge)
        {
            if (k.spaceKey.wasPressedThisFrame) horloge.Basculer(); if (k.numpadPlusKey.wasPressedThisFrame || k.equalsKey.wasPressedThisFrame) horloge.Accelerer();
            if (k.numpadMinusKey.wasPressedThisFrame || k.minusKey.wasPressedThisFrame || k.FindKeyOnCurrentKeyboardLayout("-")?.wasPressedThisFrame == true) horloge.Ralentir();
        }
    }
}
