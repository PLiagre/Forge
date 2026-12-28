using System;
using UnityEngine;

namespace Forge.Montagne
{
    // Les pierres du kit, telles que `roches.py` les a faites : des éclats tombés d'une falaise, et des galets que l'eau a roulés.
    // Chacune a trois niveaux de détail, du plus proche au plus lointain.
    public sealed class RochesDeMontagne : ScriptableObject
    {
        [Serializable] public struct Roche { public string nom; public bool eclat; public Vector3 taille; public Mesh[] maillages; }
        public Roche[] roches = Array.Empty<Roche>();
    }
}
