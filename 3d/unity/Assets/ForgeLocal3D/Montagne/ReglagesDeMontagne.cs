using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Forge.Montagne
{
    // Tout ce que la ville de montagne emporte dans le jeu : un seul asset, que ses scènes nomment. Rempli par
    // `FabriqueDeMontagne` ; ainsi un shader ou une texture ne manque jamais au build sans qu'on le voie dans l'éditeur.
    public sealed class ReglagesDeMontagne : ScriptableObject
    {
        [Serializable]
        public sealed class CielPhotographie
        {
            public string nom = "";
            public float lueur;           // l'azimut du soleil dans l'image, en degrés depuis son bord gauche
            public float[] quartiers;     // la lumière qui tombe de 12 × 6 quartiers, de l'horizon au zénith, trois couleurs chacun
            [NonSerialized] public Texture2D image;
        }
        [Serializable] sealed class DocumentDesCiels { public CielPhotographie[] ciels; }

        public KitDeMontagne kit;
        public MatieresDeMontagne sol;
        public ArbresDeMontagne arbres;
        public RochesDeMontagne roches;
        public CorpsDeMontagne[] corps, gardes; // dans l'ordre de `PeupleDeLaCite.CORPS`, puis de `GuetteursDeLaCite.CORPS`
        public Shader shaderBati, shaderSol, shaderCiel, shaderHauteur, shaderOuverture, shaderArbre, shaderArbreLoin, shaderHerbe, shaderLointain, shaderEau, shaderRoche, shaderHerbeHaute, shaderTrait, shaderFumee, shaderFlamme, shaderBrasier, shaderPoussiere, shaderFracas, shaderGens, shaderAccessoires;
        public Texture2D cielHiver, cielAutomne, lointain;
        public TextAsset ciels;
        public UniversalRenderPipelineAsset pipeline;
        public VolumeProfile image;

        // Les ciels décrits par `ciels.json`, chacun avec son image.
        public CielPhotographie Ciel(string nom)
        {
            var document = JsonUtility.FromJson<DocumentDesCiels>(ciels.text);
            foreach (var c in document.ciels)
                if (c.nom == nom)
                {
                    if (c.quartiers == null || c.quartiers.Length != 12 * 6 * 3) throw new InvalidOperationException("ciel « " + nom + " » : quartiers incomplets");
                    c.image = nom == "hiver" ? cielHiver : nom == "automne" ? cielAutomne : null;
                    if (c.image == null) throw new InvalidOperationException("ciel « " + nom + " » sans image");
                    return c;
                }
            throw new InvalidOperationException("ciel inconnu : " + nom);
        }
    }
}
