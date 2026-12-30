using Forge.Montagne;
using UnityEngine;

namespace Forge.Bataille
{
    // Tout ce que la bataille emporte dans le jeu : un seul asset, que sa scène nomme. Rempli par `FabriqueDeBataille` ; ainsi un shader
    // ou un corps ne manque jamais au build sans qu'on le voie dans l'éditeur. La terre, les arbres et la lumière sont ceux de la montagne.
    public sealed class ReglagesDeBataille : ScriptableObject
    {
        public ReglagesDeMontagne montagne;
        public CorpsDeMontagne[] corps;     // dans l'ordre de `Soldats.CORPS`
        public Shader shaderSoldats, shaderEnseignes, shaderTraits, shaderPoussiere, shaderPietinement, shaderMarques, shaderFracas;
    }
}
