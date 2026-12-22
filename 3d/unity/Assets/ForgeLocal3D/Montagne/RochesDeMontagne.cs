using System;
using UnityEngine;

namespace Forge.Montagne
{
    // Les rochers du kit, tels que `roches.py` les a faits : des parois, qui se plaquent contre une pente, et des blocs, qu'on
    // pose dessus. Chacun a trois niveaux de détail, du plus proche au plus lointain.
    public sealed class RochesDeMontagne : ScriptableObject
    {
        [Serializable] public struct Roche { public string nom; public bool paroi; public Vector3 taille; public Mesh[] maillages; }
        public Roche[] roches = Array.Empty<Roche>();
    }
}
