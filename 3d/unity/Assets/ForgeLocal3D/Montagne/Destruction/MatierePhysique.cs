using System;
using UnityEngine;

namespace Forge.Montagne.Destruction
{
    public enum FamilleMatiere
    {
        Pierre,
        Enduit,
        Bois,
        Toit,
        Verre,
        Metal,
    }

    // Propriétés physiques réelles d'une matière du kit : densité (kg/m³), résistance à la fracture,
    // ténacité des liaisons structurelles, couleur de poussière et couche intérieure exposée à la cassure.
    public readonly struct ProprietesMatiere
    {
        public readonly FamilleMatiere famille;
        public readonly float densite;             // kg/m³
        public readonly float resistanceImpact;    // énergie (J équivalents) pour fracturer une cellule standard
        public readonly float tenueLien;           // force (N équivalents) d'une liaison structurelle
        public readonly float seuilCasseChute;     // vitesse d'impact (m/s) provoquant une fracture secondaire
        public readonly float epaisseurTranche;    // épaisseur réaliste (m) de la paroi fracturée
        public readonly float inflammabilite;      // 0..1 : facilité à prendre feu après explosion
        public readonly float rebond;
        public readonly float friction;
        public readonly string coucheInterieure;   // matière exposée sur les faces de coupe
        public readonly Color couleurPoussiere;

        public ProprietesMatiere(
            FamilleMatiere famille, float densite, float resistanceImpact, float tenueLien,
            float seuilCasseChute, float epaisseurTranche, float inflammabilite,
            float rebond, float friction, string coucheInterieure, Color couleurPoussiere)
        {
            this.famille = famille;
            this.densite = densite;
            this.resistanceImpact = resistanceImpact;
            this.tenueLien = tenueLien;
            this.seuilCasseChute = seuilCasseChute;
            this.epaisseurTranche = epaisseurTranche;
            this.inflammabilite = inflammabilite;
            this.rebond = rebond;
            this.friction = friction;
            this.coucheInterieure = coucheInterieure;
            this.couleurPoussiere = couleurPoussiere;
        }
    }

    // Table de correspondance entre les couches du kit (`MatieresDeMontagne`) et les propriétés physiques.
    public static class MatierePhysique
    {
        public static readonly ProprietesMatiere PierreRempart = new ProprietesMatiere(
            FamilleMatiere.Pierre, 2350f, 155f, 34000f, 7.2f, 0.34f, 0.05f, 0.12f, 0.80f,
            "rempart", new Color(0.68f, 0.66f, 0.62f, 0.88f));

        public static readonly ProprietesMatiere PierreMoellons = new ProprietesMatiere(
            FamilleMatiere.Pierre, 2150f, 125f, 27000f, 6.4f, 0.28f, 0.08f, 0.12f, 0.78f,
            "moellons", new Color(0.64f, 0.60f, 0.54f, 0.86f));

        public static readonly ProprietesMatiere EnduitTorchis = new ProprietesMatiere(
            FamilleMatiere.Enduit, 1450f, 72f, 15500f, 5.2f, 0.22f, 0.38f, 0.10f, 0.75f,
            "torchis", new Color(0.76f, 0.70f, 0.59f, 0.85f));

        public static readonly ProprietesMatiere BoisCharpente = new ProprietesMatiere(
            FamilleMatiere.Bois, 680f, 65f, 18500f, 9.5f, 0.18f, 0.85f, 0.22f, 0.60f,
            "poutre", new Color(0.54f, 0.43f, 0.32f, 0.78f));

        public static readonly ProprietesMatiere ToitArdoise = new ProprietesMatiere(
            FamilleMatiere.Toit, 1250f, 52f, 11000f, 5.0f, 0.14f, 0.32f, 0.16f, 0.65f,
            "poutre", new Color(0.46f, 0.47f, 0.50f, 0.80f));

        public static readonly ProprietesMatiere ToitChaume = new ProprietesMatiere(
            FamilleMatiere.Toit, 320f, 34f, 7800f, 6.0f, 0.18f, 1.0f, 0.08f, 0.72f,
            "chaume", new Color(0.66f, 0.58f, 0.40f, 0.82f));

        public static readonly ProprietesMatiere Verre = new ProprietesMatiere(
            FamilleMatiere.Verre, 2500f, 15f, 4000f, 3.0f, 0.08f, 0f, 0.15f, 0.40f,
            "verre", new Color(0.82f, 0.86f, 0.90f, 0.60f));

        public static readonly ProprietesMatiere Metal = new ProprietesMatiere(
            FamilleMatiere.Metal, 7800f, 260f, 55000f, 18f, 0.14f, 0f, 0.30f, 0.45f,
            "fer", new Color(0.40f, 0.38f, 0.36f, 0.70f));

        public static ProprietesMatiere PourId(string id)
        {
            switch (id)
            {
                case "rempart":
                case "pierre_taille":
                    return PierreRempart;
                case "moellons":
                case "pierre_enduite":
                    return PierreMoellons;
                case "enduit":
                case "torchis":
                    return EnduitTorchis;
                case "poutre":
                case "planches":
                case "rondins":
                case "bois_clair":
                case "toile":
                case "couleurs":
                    return BoisCharpente;
                case "ardoise":
                case "bardeaux":
                case "tuiles":
                    return ToitArdoise;
                case "chaume":
                    return ToitChaume;
                case "verre":
                    return Verre;
                case "fer":
                    return Metal;
                default:
                    return PierreMoellons;
            }
        }

        public static ProprietesMatiere PourCouche(MatieresDeMontagne matieres, byte couche)
        {
            if (matieres == null || matieres.couches == null || couche >= matieres.couches.Length)
                return PierreMoellons;
            return PourId(matieres.couches[couche].id);
        }

        public static byte CoucheInterieure(MatieresDeMontagne matieres, ProprietesMatiere p)
        {
            if (matieres == null || matieres.couches == null) return 0;
            for (int i = 0; i < matieres.couches.Length; i++)
                if (matieres.couches[i].id == p.coucheInterieure)
                    return (byte)i;
            return 0;
        }

        // Cache de matériaux physiques PhysX partagés par famille de matière.
        static readonly PhysicsMaterial[] materiels = new PhysicsMaterial[6];
        static PhysicsMaterial materielBoulet;
        static PhysicsMaterial materielSol;

        public static PhysicsMaterial MaterielPhysique(ProprietesMatiere p)
        {
            int idx = (int)p.famille;
            if (materiels[idx] == null)
            {
                materiels[idx] = new PhysicsMaterial("Forge_" + p.famille)
                {
                    bounciness = p.rebond,
                    dynamicFriction = p.friction,
                    staticFriction = Mathf.Min(0.95f, p.friction + 0.08f),
                    bounceCombine = PhysicsMaterialCombine.Average,
                    frictionCombine = PhysicsMaterialCombine.Average,
                };
            }
            return materiels[idx];
        }

        public static PhysicsMaterial MaterielBoulet()
        {
            if (materielBoulet == null)
            {
                materielBoulet = new PhysicsMaterial("Forge_Boulet")
                {
                    bounciness = 0.28f,
                    dynamicFriction = 0.42f,
                    staticFriction = 0.50f,
                    bounceCombine = PhysicsMaterialCombine.Maximum,
                    frictionCombine = PhysicsMaterialCombine.Minimum,
                };
            }
            return materielBoulet;
        }

        public static PhysicsMaterial MaterielSol()
        {
            if (materielSol == null)
            {
                materielSol = new PhysicsMaterial("Forge_Sol")
                {
                    bounciness = 0.14f,
                    dynamicFriction = 0.78f,
                    staticFriction = 0.86f,
                    bounceCombine = PhysicsMaterialCombine.Average,
                    frictionCombine = PhysicsMaterialCombine.Average,
                };
            }
            return materielSol;
        }
    }
}
