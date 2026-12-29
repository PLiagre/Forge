using System;
using System.Collections.Generic;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Où est chaque pièce d'une charrette à un instant : la caisse penche avec le sol que touchent ses roues et celui où va sa bête ; chaque
    // roue a tourné de ce qu'elle a roulé. Les pièces de la famille `attelages` ont leur avant vers −z et leur gauche vers +x. Rien ici ne
    // touche au décor : un essai le joue seul.
    public struct Montage
    {
        public float3 ou; public quaternion caisse;                                    // le pied de l'essieu, au sol ; comment penche la caisse
        public float3 gauche, droite; public quaternion roueGauche, roueDroite;        // les deux moyeux, et leurs roues
        public Assise bete; public quaternion vers;                                    // le sol sous la bête, et où elle regarde : ses os font le reste

        public static Montage De(in Allant a, Func<float2, float> altitude)
        {
            float2 cote = Attelage.Gauche(a.sens) * Attelage.VOIE; var bete = Assise.De(a.ou.xz + a.sens * Attelage.TIMON, a.sens, altitude); float g = Sous(a.ou.xz + cote, a.sens, altitude), d = Sous(a.ou.xz - cote, a.sens, altitude), axe = (g + d) / 2; var ou = new float3(a.ou.x, axe, a.ou.z);
            var vers = quaternion.RotateY(LieuxDeLaCite.Cap(a.sens) + math.PI); var caisse = math.mul(vers, math.mul(quaternion.RotateX(math.atan2(bete.ou.y - axe, Attelage.TIMON)), quaternion.RotateZ(math.atan2(g - d, 2 * Attelage.VOIE))));
            float3 Moyeu(float x) => ou + math.mul(caisse, new float3(x, Attelage.ROUE, 0)); quaternion Roue(float roule) => math.mul(caisse, quaternion.RotateX(-(roule / Attelage.ROUE) % (2 * math.PI)));
            return new Montage { ou = ou, caisse = caisse, gauche = Moyeu(Attelage.VOIE), droite = Moyeu(-Attelage.VOIE), roueGauche = Roue(a.gauche), roueDroite = Roue(a.droite), bete = bete, vers = vers };
        }
        // La longe, de l'anneau du mors à la main de qui mène la bête : `os`, la bête à cet instant ; `main`, où le geste du meneur tient la sienne.
        public (float3 mors, float3 main) Longe(Os[] os, in Instant meneur, float taille, float3 main)
        {
            var tete = os[PasDuCheval.TETE]; return (bete.ou + math.mul(vers, tete.ou + math.mul(tete.tourne, PasDuCheval.MORS - PasDuCheval.Repos(PasDuCheval.TETE))), meneur.ou + math.mul(quaternion.RotateY(meneur.cap), main * taille));
        }
        // Le sol sous une roue : elle enjambe un creux plus étroit qu'elle, et monte sur une marche avant de l'atteindre.
        static float Sous(float2 p, float2 sens, Func<float2, float> altitude)
        {
            const float R = Attelage.ROUE, PAS = 0.04f; float h = float.MinValue; for (int k = -10; k <= 10; k++) { float d = k * PAS; h = math.max(h, altitude(p + sens * d) - R + math.sqrt(R * R - d * d)); } return h;
        }

        const float FOND = 0.84f; // le plancher de la caisse
        static float4 P(float x, float y, float z, float tour = 0) => new float4(x, FOND + y, z, tour);
        static readonly float4[] SACS = { P(-0.30f, 0, -0.85f, -1.5f), P(0.28f, 0, -0.82f, -1.62f), P(-0.28f, 0, -0.05f, -1.55f), P(0.30f, 0, -0.02f, -1.6f), P(-0.30f, 0, 0.75f, -1.5f), P(0.30f, 0, 0.72f, -1.66f), P(0, 0.25f, -0.50f, -0.1f), P(0.02f, 0.25f, 0.25f, 0.1f) };
        // Ce que porte la caisse, une charge d'homme après l'autre : la pièce qu'on y couche, puis où, et de combien elle tourne. Les premières
        // vont au fond ; on décharge les dernières d'abord.
        public static readonly Dictionary<string, (string piece, float4[] places)> CHARGES = new Dictionary<string, (string, float4[])>
        {
            { "farine", ("attelage_sac", SACS) }, { "grain", ("attelage_sac", SACS) }, { "pierre", ("attelage_sac", SACS) }, { "charbon", ("attelage_sac_noir", SACS) },
            { "bois", ("attelage_bille", new[] { P(-0.46f, 0, 0.02f), P(0.44f, 0, 0), P(-0.23f, 0, -0.02f), P(0.21f, 0, 0.03f), P(-0.01f, 0, 0), P(-0.34f, 0.18f, 0.02f), P(0.32f, 0.18f, 0.01f), P(-0.02f, 0.19f, 0.03f) }) },
            { "fagots", ("attelage_fagot", new[] { P(-0.40f, 0, -0.50f), P(0.40f, 0, -0.52f, 3.14f), P(0, 0, -0.49f, 0.05f), P(-0.39f, 0, 0.58f, 3.1f), P(0.39f, 0, 0.60f), P(0.01f, 0, 0.61f, 3.2f), P(-0.20f, 0.26f, -0.22f, 0.06f), P(0.21f, 0.26f, 0.28f, 3.07f) }) },
            { "planches", ("attelage_planches", new[] { P(-0.42f, 0, 0.09f), P(0.42f, 0, 0.12f, 0.01f), P(-0.15f, 0, 0.10f, -0.01f), P(0.15f, 0, 0.08f), P(-0.40f, 0.088f, 0.12f, 0.02f), P(0.41f, 0.088f, 0.09f, -0.01f), P(-0.14f, 0.088f, 0.09f), P(0.15f, 0.088f, 0.13f, -0.02f) }) },
        };
    }
}
