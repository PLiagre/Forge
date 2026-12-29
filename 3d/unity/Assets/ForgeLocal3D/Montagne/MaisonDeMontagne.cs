using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    public enum UsageDeMaison { Logis, Echoppe, Etable }

    // Ce que le plan dit d'une maison. Tout le reste — percements, teintes, usure — vient de sa graine : la même maison est
    // toujours la même, et deux voisines ne se ressemblent pas.
    public sealed class FicheDeMaison
    {
        public uint graine = 1;
        public int niveau = 2;                   // 1 pauvre, bois et chaume ; 2 aisée, pans de bois ; 3 riche, pierre et ardoise
        public float largeur = 6, profondeur = 9; // en mètres ; les travées s'étirent d'un rien pour tomber juste
        public int etages = 1;                   // au-dessus du rez-de-chaussée
        public UsageDeMaison usage = UsageDeMaison.Logis;
        public bool pignonSurRue = true;
        public float voisinGauche, voisinDroit;  // hauteur sous laquelle un mur mitoyen cache le nôtre ; 0, rien ne le cache
        public bool nuGauche, nuDroit;           // la voisine est à terre pour un temps : son mur mitoyen paraît, aveugle
        public bool dosVisible = true;
        public string classe;                    // celle de son quartier (`plan_de_chambery.py`) : ses couleurs, son toit, ses ornements ; nul, aucune
        public int enseigne = -1;                // ce que pend une échoppe : 0 une planche nue, 1 à 10 un métier peint ; -1, d'après la graine
        public float4 sol;                       // le terrain aux coins (avant gauche, avant droit, fond gauche, fond droit), depuis le seuil
    }

    // Une maison composée : ses pièces, ses teintes, son vieillissement, et les points que d'autres viennent habiter.
    public sealed class MaisonComposee
    {
        public readonly List<Pose> poses = new List<Pose>(256);
        public Color32[] teintes;
        public Gauchissement gauchissement;
        public float4 emprise;                                // x0, z0, x1, z1 au sol
        public float4[] pleins;                               // ce qui y arrête un passant, quand on passe à travers ; nul : toute l'emprise
        public byte hasard;
        public float hauteurDuMur, hauteurDuFaite;
        public readonly List<float3> conduits = new List<float3>(2); // d'où sort la fumée
        public float3 porte;                                  // le milieu du seuil
        public float3 enseigne;                               // où pendre une enseigne ; NaN si nulle part
        public int2 rabats;                                   // combien de travées couvre le toit rabattu, au début du faîte et à sa fin ; 0, un pignon droit
        public readonly List<(float3 ou, float2 mur)> planchers = new List<(float3, float2)>(); // d'un échafaudage : le milieu de chaque plancher, et de quel côté est le mur
    }

    public static class CompositionDeMaison
    {
        // Le profil du toit, le même que `kit.py`.
        const float DEBORD = 0.42f, RETOUR = 0.45f;
        static readonly float PENTE = math.tan(math.radians(54)), COYAU = math.tan(math.radians(37));
        const float T = KitDeMontagne.TRAVEE;

        public static float HauteurDuToit(float l, float x)
        {
            x = math.min(x, l - x);
            float z0 = 0.1f, z1 = z0 + RETOUR * COYAU;
            return x < RETOUR ? z0 + x * COYAU : z1 + (x - RETOUR) * PENTE;
        }

        // La hauteur des murs d'une maison, du seuil à l'égout : ce qui cache le mur mitoyen de sa voisine.
        public static float HauteurDuMur(int etages) => KitDeMontagne.RDC + math.max(0, etages) * (KitDeMontagne.ETAGE + KitDeMontagne.PLANCHER);

        // Les teintes d'un objet posé seul, tirées de sa graine comme celles d'une maison aisée.
        public static Color32[] TeinterUnObjet(MatieresDeMontagne matieres, uint graine)
        {
            var r = new Random(math.max(1u, graine * 747796405u)); var teintes = Teinter(matieres, 2, ref r, BRUT);
            teintes[matieres.Indice("toile")] = Varier(JUTES[r.NextInt(0, JUTES.Length)], ref r, 0.08f); // un sac n'est jamais teint
            return teintes;
        }

        // Les teintes d'un ouvrage qui n'est pas une maison.
        public static Color32[] TeindreUnOuvrage(MatieresDeMontagne matieres, int niveau, ref Random r) => Teinter(matieres, niveau, ref r, BRUT);

        enum Face { Avant, Droite, Fond, Gauche }

        sealed class Chantier
        {
            public KitCharge kit; public MaisonComposee m; public FicheDeMaison f; public Random r;
            public float W, D; public int nx, nz; public float2 glisse;

            public void Poser(string piece, float3 ou, float angle = 0, float3? echelle = null, float2 glisse = default, int recul = 0) =>
                m.poses.Add(new Pose { piece = kit.Rang(piece), ou = ou, angle = angle, echelle = echelle ?? new float3(1), glisse = glisse + this.glisse, recul = (byte)recul });

            // L'origine, l'angle, le nombre de travées et leur étirement d'une face, pour un étage dont l'avant est en z = zf.
            public (float3 o, float angle, int n, float s) Cadre(Face face, float y, float zf)
            {
                switch (face)
                {
                    case Face.Avant: return (new float3(0, y, zf), 0, nx, W / (nx * T));
                    case Face.Droite: return (new float3(W, y, zf), -math.PI / 2, nz, (D - zf) / (nz * T));
                    case Face.Fond: return (new float3(W, y, D), math.PI, nx, W / (nx * T));
                    default: return (new float3(0, y, D), math.PI / 2, nz, (D - zf) / (nz * T));
                }
            }

            static float3 Le(float angle) => new float3(math.cos(angle), 0, -math.sin(angle));

            // Une pièce posée sur la travée k d'une face ; `large`, son nombre de travées ; retournée, elle garde sa place.
            public void Travee(string piece, Face face, float y, float zf, int k, int large = 1, bool miroir = false, int recul = 0)
            {
                var (o, angle, _, s) = Cadre(face, y, zf);
                float x = (miroir ? k + large : k) * T * s;
                Poser(piece, o + Le(angle) * x, angle, new float3(miroir ? -s : s, 1, 1), new float2(k * T + (int)face * 4.3f, y), recul);
            }
            public void Entre(string piece, Face face, float y, float zf, float k, int recul = 0)
            {
                var (o, angle, _, s) = Cadre(face, y, zf);
                Poser(piece, o + Le(angle) * (k * T * s), angle, null, new float2(k * 0.37f, y * 0.61f), recul);
            }
        }

        public static MaisonComposee Composer(KitCharge kit, FicheDeMaison f)
        {
            if (kit == null) throw new ArgumentNullException(nameof(kit));
            if (f == null) throw new ArgumentNullException(nameof(f));
            var m = new MaisonComposee();
            var c = new Chantier { kit = kit, m = m, f = f, r = new Random(math.max(1u, f.graine * 2654435761u)), W = f.largeur, D = f.profondeur };
            c.nx = math.clamp((int)math.round(f.largeur / T), 2, 8); c.nz = math.clamp((int)math.round(f.profondeur / T), 2, 12);
            // Le toit ne connaît que trois à six travées de portée.
            if (f.pignonSurRue) c.nx = math.clamp(c.nx, 3, 6); else c.nz = math.clamp(c.nz, 3, 6);
            c.glisse = c.r.NextFloat2(0, 7);
            ref Random r = ref c.r;

            string bas, haut, couverture, pignon;
            switch (f.niveau)
            {
                case 1: bas = r.NextFloat() < 0.6f ? "torchis" : "planches"; haut = r.NextFloat() < 0.5f ? bas : "planches"; couverture = "chaume"; pignon = haut; break;
                case 2: bas = r.NextFloat() < 0.6f ? "moellons" : "colombage"; haut = "colombage"; couverture = "bardeaux"; pignon = "colombage"; break;
                case 3: bas = r.NextFloat() < 0.5f ? "moellons" : "pierre_enduite"; haut = r.NextFloat() < 0.6f ? "enduit" : "pierre_enduite"; couverture = "ardoise"; pignon = "enduit"; break;
                default: throw new ArgumentOutOfRangeException(nameof(f), f.niveau, "un niveau de 1 à 3");
            }
            // La tuile de terre cuite dit le bourgeois ; une maison riche garde plus souvent l'ardoise. Ce qui fait l'allure d'un toit a ses
            // propres tirages : une maison garde ses murs, quel que soit son quartier.
            var allure = new Random(math.max(1u, math.hash(new uint2(f.graine, 77u)))); var g = Genre(f.classe);
            if (f.niveau > 1 && allure.NextFloat() < (f.niveau == 2 ? g.tuiles : g.tuiles * 0.4f)) couverture = "tuiles";
            bool boise(string matiere) => matiere == "colombage" || matiere == "torchis" || matiere == "planches";

            // Les étages, de bas en haut : leur base, leur hauteur, et de combien ils avancent sur la rue.
            int n = 1 + math.max(0, f.etages);
            var y = new float[n]; var zf = new float[n];
            for (int s = 1; s < n; s++)
            {
                y[s] = y[s - 1] + (s == 1 ? KitDeMontagne.RDC : KitDeMontagne.ETAGE) + KitDeMontagne.PLANCHER;
                bool avance = f.niveau == 2 && r.NextFloat() < (s == 1 ? 0.85f : 0.55f);
                zf[s] = zf[s - 1] - (avance ? KitDeMontagne.SAILLIE : 0);
            }
            float yt = y[n - 1] + (n == 1 ? KitDeMontagne.RDC : KitDeMontagne.ETAGE), zt = zf[n - 1];
            m.hauteurDuMur = yt;

            for (int s = 0; s < n; s++)
            {
                string e = s == 0 ? "rdc" : "etage", matiere = s == 0 ? bas : haut;
                float sommet = y[s] + (s == 0 ? KitDeMontagne.RDC : KitDeMontagne.ETAGE);
                Facade(c, s, e, matiere, y[s], zf[s]);
                foreach (Face face in new[] { Face.Droite, Face.Fond, Face.Gauche })
                {
                    bool nu = face == Face.Droite ? f.nuDroit : face == Face.Gauche && f.nuGauche; float cache = Cache(f, face);
                    if (cache >= sommet - 0.05f) continue;
                    // Chaque côté a ses propres tirages : une voisine qui vient ou s'en va ne change rien à la façade.
                    int k = c.Cadre(face, 0, 0).n; var cote = new Random(math.max(1u, math.hash(new uint3(f.graine, (uint)s, (uint)face))));
                    for (int q = 0; q < k; q++)
                        c.Travee(Percer(ref cote, kit, e, matiere, q, nu || cache > 0 ? 0 : face == Face.Fond ? 0.4f : 0.22f, false), face, y[s], zf[s], q, recul: face == Face.Fond ? 1 : 0);
                    if (boise(matiere)) for (int q = 1; q < k; q++) c.Entre(e + "_poteau", face, y[s], zf[s], q, 1);
                }
                // Les angles : poteau cornier ou chaîne de pierre.
                string angle = e + (boise(matiere) ? "_poteau_cornier" : "_chaine_d_angle");
                c.Poser(angle, new float3(0, y[s], zf[s]), 0);
                c.Poser(angle, new float3(c.W, y[s], zf[s]), 0, new float3(-1, 1, 1));
                if (f.dosVisible) { c.Poser(angle, new float3(0, y[s], c.D), math.PI / 2, null, default, 1); c.Poser(angle, new float3(c.W, y[s], c.D), math.PI, null, default, 1); }
                if (s > 0)
                {
                    bool avance = zf[s] < zf[s - 1] - 0.01f;
                    for (int q = 0; q < c.nx; q++) c.Travee(avance ? "encorbellement" : boise(matiere) ? "solives" : "bandeau", Face.Avant, y[s], avance ? zf[s - 1] : zf[s], q);
                    if (avance) for (int q = 0; q <= c.nx; q++) c.Entre("aisselier", Face.Avant, y[s], zf[s - 1], math.clamp(q, 0.08f, c.nx - 0.08f));
                    foreach (Face face in new[] { Face.Droite, Face.Fond, Face.Gauche })
                    {
                        if (Cache(f, face) >= y[s] - 0.05f) continue;
                        for (int q = 0; q < c.Cadre(face, 0, 0).n; q++) c.Travee(boise(matiere) ? "solives" : "bandeau", face, y[s], zf[s], q, recul: 1);
                    }
                }
            }
            foreach (Face face in new[] { Face.Avant, Face.Droite, Face.Fond, Face.Gauche })
            {
                if (face != Face.Avant && Cache(f, face) > 0) continue;
                for (int q = 0; q < c.Cadre(face, 0, 0).n; q++) c.Travee("soubassement_" + (q & 1), face, 0, 0, q, recul: face == Face.Avant ? 0 : 1);
            }
            Toiture(c, couverture, pignon, yt, zt, ref allure);
            Cloisonner(c, pignon, y, yt, zt);
            Abords(c, n, y, zf);
            Adosser(c, n, y, zf);
            Glacer(c, yt, zt);
            Flanquer(c, couverture, n, y, zf, ref allure);

            m.teintes = Teinter(kit.Matieres, f.niveau, ref r, g);
            m.hasard = (byte)r.NextInt(0, 256);
            m.emprise = new float4(0, math.min(0, zt), c.W, c.D); if (zt < 0) m.pleins = new[] { new float4(0, 0, c.W, c.D) }; // on passe sous un étage en encorbellement
            // Les pans de bois s'écartent de l'aplomb, la pierre à peine ; une mitoyenne tient sa voisine, et penche peu de son côté.
            float vieux = f.niveau == 3 ? 0.006f : f.niveau == 2 ? 0.013f : 0.021f, seule = f.voisinGauche > 0 || f.voisinDroit > 0 ? 0.3f : 1;
            m.gauchissement = new Gauchissement
            {
                penche = r.NextFloat2(-1, 1) * vieux * new float2(seule, 1),
                creux = r.NextFloat(0.04f, f.niveau == 1 ? 0.42f : f.niveau == 2 ? 0.3f : 0.12f),
                mur = yt, sommet = m.hauteurDuFaite,
                faite = f.pignonSurRue ? new float2(zt, c.D) : new float2(0, c.W), faiteEnZ = f.pignonSurRue,
                phases = r.NextFloat3(0, 6.28f), onde = f.niveau == 3 ? 0.01f : f.niveau == 2 ? 0.026f : 0.034f,
            };
            return m;
        }

        // La hauteur sous laquelle rien ne se voit de cette face.
        static float Cache(FicheDeMaison f, Face face) => face == Face.Droite ? f.nuDroit ? 0 : f.voisinDroit : face == Face.Gauche ? f.nuGauche ? 0 : f.voisinGauche : f.dosVisible ? 0 : float.MaxValue;

        // La pièce pleine ou percée d'une travée quelconque.
        static string Percer(ref Random r, KitCharge kit, string e, string matiere, int k, float part, bool double_)
        {
            bool fenetre = r.NextFloat() < part;
            switch (matiere)
            {
                case "colombage":
                    if (fenetre) return e + (double_ ? "_colombage_fenetre_double_" : "_colombage_fenetre_") + r.NextInt(0, 3);
                    float q = r.NextFloat();
                    return e + "_colombage_" + (q < 0.4f ? "grille" : q < 0.68f ? "croix" : q < 0.86f ? "fourche" : "decharge");
                case "planches": return e + (fenetre ? "_planches_fenetre_" : "_planches_plein_") + r.NextInt(0, 2);
                case "torchis": return e + (fenetre ? "_torchis_fenetre_" : "_torchis_plein_") + r.NextInt(0, 2);
                case "enduit": return e + (fenetre ? double_ ? "_enduit_meneaux" : "_enduit_fenetre" : "_enduit_plein");
                case "pierre_enduite": return e + (fenetre ? double_ ? "_pierre_enduite_meneaux_" : "_pierre_enduite_fenetre_" : "_pierre_enduite_plein_") + (k & 1);
                default: return e + (fenetre ? "_moellons_fenetre_" : "_moellons_plein_") + (k & 1);
            }
        }

        // La façade sur rue : la porte et l'échoppe en bas, des baies ordonnées aux étages.
        static void Facade(Chantier c, int s, string e, string matiere, float y, float zf)
        {
            ref Random r = ref c.r; int n = c.nx;
            bool poteaux = matiere == "colombage" || matiere == "torchis" || matiere == "planches";
            if (s == 0)
            {
                int porte = r.NextBool() ? 0 : n - 1, ouvrage = -1;
                if (n >= 4 && r.NextFloat() < 0.35f) porte = r.NextInt(1, n - 1);
                string grand = c.f.usage == UsageDeMaison.Echoppe ? "rdc_" + matiere + "_echoppe" : c.f.usage == UsageDeMaison.Etable ? "rdc_" + matiere + "_etable" : null;
                if (grand != null && !c.kit.Connait(grand)) grand = c.f.usage != UsageDeMaison.Echoppe ? "rdc_planches_etable" : matiere == "planches" ? "rdc_torchis_echoppe" : "rdc_enduit_echoppe";
                if (grand != null && n >= 3) { if (porte > 0 && porte < n - 1) porte = 0; ouvrage = porte == 0 ? n - 2 : 0; }
                for (int k = 0; k < n; k++)
                {
                    if (k == ouvrage) { c.Travee(grand, Face.Avant, y, zf, k, 2); k++; continue; }
                    if (k == porte)
                    {
                        string piece = matiere == "colombage" ? "rdc_colombage_porte_" + r.NextInt(0, 2) : matiere == "moellons" || matiere == "pierre_enduite" ? "rdc_" + matiere + "_porte_" + (k & 1) : "rdc_" + matiere + "_porte";
                        c.Travee(piece, Face.Avant, y, zf, k);
                        float sx = c.W / (n * T);
                        c.m.porte = new float3((k + 0.5f) * T * sx, 0, zf);
                        continue;
                    }
                    if ((matiere == "moellons" || matiere == "pierre_enduite") && r.NextFloat() < 0.25f) { c.Travee("rdc_" + matiere + "_soupirail_" + (k & 1), Face.Avant, y, zf, k); continue; }
                    c.Travee(Percer(ref r, c.kit, e, matiere, k, 0.6f, false), Face.Avant, y, zf, k, miroir: matiere == "colombage" && r.NextBool());
                }
                if (poteaux) for (int k = 1; k < n; k++) if (ouvrage < 0 || k != ouvrage + 1) c.Entre("rdc_poteau", Face.Avant, y, zf, k);
                return;
            }
            // Aux étages : les bords contreventés, les baies au milieu, une ordonnance symétrique à une fantaisie près.
            bool large = r.NextFloat() < 0.55f;
            for (int k = 0; k < n; k++)
            {
                int bord = math.min(k, n - 1 - k); bool droite = k > (n - 1) / 2;
                string piece;
                if (matiere == "colombage")
                {
                    if (bord == 0 && n > 3) piece = "etage_colombage_" + (large ? "decharge" : "fourche");
                    else if (bord == 0) piece = large ? "etage_colombage_decharge" : "etage_colombage_fenetre_" + r.NextInt(0, 3);
                    else if (n >= 5 && bord == 2) piece = "etage_colombage_" + (r.NextBool() ? "croix" : "grille");
                    else piece = (large || n == 3 ? "etage_colombage_fenetre_double_" : "etage_colombage_fenetre_") + r.NextInt(0, 3);
                }
                else piece = Percer(ref r, c.kit, e, matiere, k, bord == 0 && n > 3 ? 0.35f : 0.8f, large && matiere != "planches");
                // Une décharge monte vers le milieu de la façade.
                c.Travee(piece, Face.Avant, y, zf, k, miroir: matiere == "colombage" && droite);
            }
            if (poteaux) for (int k = 1; k < n; k++) c.Entre("etage_poteau", Face.Avant, y, zf, k);
        }

        // Le bout libre d'un toit : un pignon droit, une demi-croupe qui en rabat la pointe, ou une croupe entière. `place` : les
        // travées qu'il peut prendre au faîte.
        static string Bout(ref Random r, FicheDeMaison f, int portee, int place)
        {
            float t = r.NextFloat(), demi = f.niveau == 1 ? 0.34f : f.niveau == 2 ? 0.3f : 0.2f, croupe = f.niveau == 1 ? 0.34f : f.niveau == 2 ? 0.2f : 0.34f;
            string choix = t < croupe ? "croupe" : t < croupe + demi ? "demi" : "avant"; if (choix == "croupe" && place < TraveesDUneCroupe(portee) + 1) choix = "demi";
            return choix == "demi" && place < 1 ? "avant" : choix;
        }
        static int TraveesDUneCroupe(int portee) => portee == 3 ? 1 : 2; // `travees_du_bout`, dans toitures.py
        // Où commence le faîte derrière une croupe, en mètres.
        static float Recul(string bout, int portee) => bout != "croupe" ? 0 : portee == 3 ? 1.5f : portee == 4 ? 2.1f : portee == 5 ? 2.6f : 3.0f;

        static void Toiture(Chantier c, string couverture, string style, float yt, float zt, ref Random allure)
        {
            ref Random r = ref c.r; var f = c.f; float W = c.W, D = c.D; bool sur_rue = f.pignonSurRue;
            float portee = sur_rue ? W : D - zt; int travees = sur_rue ? c.nx : c.nz, rangs = sur_rue ? c.nz : c.nx;
            string t = "toit_" + couverture + "_" + travees + "_", p = "pignon_" + style + "_" + travees;
            float kit = travees * T, large = portee / kit, epais = couverture == "chaume" ? 0.3f : 0.03f, longueur = sur_rue ? D - zt : W, s = longueur / (rangs * T);
            c.m.hauteurDuFaite = yt + HauteurDuToit(kit, kit / 2) + epais;
            // Le faîte va du devant au fond, ou de la droite à la gauche. Un bout mitoyen reste plat ; un bout libre se rabat parfois, et le
            // milieu du faîte tient toujours debout.
            bool libreA = sur_rue || f.voisinDroit <= 0, libreB = sur_rue || f.voisinGauche <= 0; string a = libreA ? Bout(ref allure, f, travees, rangs / 2) : "plat", b = libreB ? Bout(ref allure, f, travees, rangs / 2) : "plat";
            int prisA = a == "croupe" ? TraveesDUneCroupe(travees) : a == "demi" ? 1 : 0, prisB = b == "croupe" ? TraveesDUneCroupe(travees) : b == "demi" ? 1 : 0; c.m.rabats = new int2(prisA, prisB);
            float3 debut = sur_rue ? new float3(0, yt, zt) : new float3(W, yt, zt), fin = sur_rue ? new float3(W, yt, D) : new float3(0, yt, D), le = sur_rue ? new float3(0, 0, 1) : new float3(-1, 0, 0); float angle = sur_rue ? 0 : -math.PI / 2;
            for (int k = prisA; k < rangs - prisB; k++) c.Poser(t + "courant", debut + le * (k * T * s), angle, new float3(large, 1, s));
            c.Poser(t + a, debut, angle, new float3(large, 1, prisA > 0 ? s : 1)); c.Poser(t + b, fin, angle + math.PI, new float3(large, 1, prisB > 0 ? s : 1), default, sur_rue ? 1 : 0);
            if (a != "croupe") c.Poser(a == "demi" ? p + "_demi" : p, debut, angle, new float3(large, 1, 1));
            if (b != "croupe") c.Poser(b == "demi" ? p + "_demi" : p, fin, angle + math.PI, new float3(large, 1, 1), new float2(5, 0), sur_rue ? 1 : 0);
            // Entre quels points du faîte, en part de sa longueur, une lucarne ou une souche tient sur un versant droit.
            float2 droit = new float2(Recul(a, travees) * s / longueur, 1 - Recul(b, travees) * s / longueur);
            // Les lucarnes, sur le versant qui regarde la rue, ou sur les deux versants d'un pignon sur rue.
            float recul = 1.0f, sur = HauteurDuToit(kit, recul / large) + (couverture == "chaume" ? 0.16f : 0);
            int lucarnes = f.niveau == 1 ? (r.NextFloat() < 0.35f ? 1 : 0) : r.NextFloat() < (f.niveau == 3 ? 0.9f : 0.55f) ? r.NextInt(1, 3) : 0;
            if (kit < 5.9f) lucarnes = 0;
            for (int k = 0; k < lucarnes; k++)
            {
                float ou = (k + 0.5f) / lucarnes + r.NextFloat(-0.08f, 0.08f), garde = 1.1f / longueur; ou = math.clamp(ou, math.min(0.5f, droit.x + garde), math.max(0.5f, droit.y - garde));
                if (!sur_rue) c.Poser("lucarne_" + couverture, new float3(W * (1 - ou), yt + sur, zt + recul), 0);
                else if ((k & 1) == 0) c.Poser("lucarne_" + couverture, new float3(recul, yt + sur, zt + (D - zt) * ou), math.PI / 2);
                else c.Poser("lucarne_" + couverture, new float3(W - recul, yt + sur, zt + (D - zt) * ou), -math.PI / 2);
            }
            // La souche de cheminée, près du faîte.
            int souches = f.niveau == 1 ? 1 : f.niveau == 2 ? 1 : 2;
            for (int k = 0; k < souches; k++)
            {
                float ou = k == 0 ? r.NextFloat(0.5f, 0.78f) : r.NextFloat(0.16f, 0.3f); ou = math.clamp(ou, math.min(0.5f, droit.x + 0.5f / longueur), math.max(0.5f, droit.y - 0.5f / longueur));
                float ecart = r.NextFloat(0.55f, 0.95f) * (r.NextBool() ? 1 : -1);
                float faite = c.m.hauteurDuFaite + r.NextFloat(0.55f, 0.95f);
                float3 souche = sur_rue ? new float3(W / 2 + ecart, faite, zt + (D - zt) * ou) : new float3(W * (1 - ou), faite, zt + (D - zt) / 2 + ecart);
                c.Poser(f.niveau == 1 || r.NextFloat() < 0.35f ? "cheminee_enduit" : "cheminee_pierre", souche, sur_rue ? math.PI / 2 : 0, new float3(f.niveau == 1 ? 0.8f : 1, 1, f.niveau == 1 ? 0.85f : 1));
                c.m.conduits.Add(souche + new float3(0, 0.3f, 0));
            }
        }

        // Les glaçons d'une travée d'égout sur deux ou trois ; le shader les rentre hors de l'hiver. Un égout contre un voisin n'en a pas.
        static void Glacer(Chantier c, float yt, float zt)
        {
            var r = new Random(math.max(1u, c.f.graine * 2246822519u)); bool pignon = c.f.pignonSurRue; int travees = pignon ? c.nz : c.nx;
            float portee = pignon ? c.W : c.D - zt, debord = 0.94f * DEBORD * portee / ((pignon ? c.nx : c.nz) * T), y = yt - 0.235f, s = (pignon ? c.D - zt : c.W) / (travees * T);
            for (int cote = 0; cote < 2; cote++)
                for (int q = 0; q < travees; q++)
                {
                    int k = r.NextInt(0, 3); if (r.NextFloat() > 0.62f || pignon && (cote == 0 ? c.f.voisinGauche : c.f.voisinDroit) > 0) continue;
                    if (pignon) c.Poser("glacons_" + k, new float3(cote == 0 ? -debord : c.W + debord, y, zt + (q + 1) * T * s), math.PI / 2, new float3(s, 1, 1));
                    else c.Poser("glacons_" + k, new float3(q * T * s, y, cote == 0 ? zt - debord : c.D + debord), 0, new float3(s, 1, 1));
                }
        }

        // Une maison en quatre maillages, dans l'ordre où on la monte : l'ossature, avec les fermes que le toit cachera ; les pans de
        // bois, dressés avec elle et remplis ensuite ; les murs qui montent d'une pièce, de pierre ou de planches ; la couverture.
        public static (MaisonComposee ossature, MaisonComposee pans, MaisonComposee murs, MaisonComposee couverture) Demonter(KitCharge kit, FicheDeMaison f, MaisonComposee m)
        {
            MaisonComposee Part() => new MaisonComposee { teintes = m.teintes, gauchissement = m.gauchissement, emprise = m.emprise, hasard = m.hasard, hauteurDuMur = m.hauteurDuMur, hauteurDuFaite = m.hauteurDuFaite, porte = m.porte, rabats = m.rabats, enseigne = new float3(float.NaN) };
            var (o, p, u, t) = (Part(), Part(), Part(), Part()); bool Dit(string nom, params string[] mots) { foreach (string mot in mots) if (nom.Contains(mot)) return true; return false; }
            foreach (var pose in m.poses)
            {
                string nom = kit.Piece(pose.piece).nom; if (pose.recul == CLOISON) continue;
                if (Dit(nom, "toit_", "lucarne_", "cheminee_")) t.poses.Add(pose);
                else if (Dit(nom, "glacons_", "enseigne", "torche")) continue;
                else if (Dit(nom, "poteau", "solives", "aisselier", "encorbellement")) o.poses.Add(pose);
                else if (Dit(nom, "_colombage", "_torchis")) p.poses.Add(pose);
                else u.poses.Add(pose);
            }
            // Les fermes, une par travée le long du faîte, et ce qui les relie ; sous elles, un étage de pierre a ses portiques.
            float yt = m.hauteurDuMur, zt = m.emprise.y, D = f.profondeur; int nx = math.clamp((int)math.round(f.largeur / T), 2, 8), nz = math.clamp((int)math.round(D / T), 2, 12); if (f.pignonSurRue) nx = math.clamp(nx, 3, 6); else nz = math.clamp(nz, 3, 6);
            int portee = f.pignonSurRue ? nx : nz, rangs = f.pignonSurRue ? nz : nx; float large = (f.pignonSurRue ? f.largeur : D - zt) / (portee * T), s = (f.pignonSurRue ? D - zt : f.largeur) / (rangs * T), angle = f.pignonSurRue ? 0 : -math.PI / 2;
            for (int k = 0; k <= rangs; k++)
            {
                float le = k * T * s; var ou = f.pignonSurRue ? new float3(0, yt, zt + le) : new float3(f.largeur - le, yt, zt);
                bool droite = k >= m.rabats.x && k <= rangs - m.rabats.y; // sous un toit rabattu, une ferme entière percerait la couverture
                if (droite) o.poses.Add(new Pose { piece = kit.Rang("ferme_" + portee), ou = ou, angle = angle, echelle = new float3(large, 1, 1) });
                if (droite && k < rangs - m.rabats.y) o.poses.Add(new Pose { piece = kit.Rang("pannes_" + portee), ou = ou, angle = angle, echelle = new float3(large, 1, s) });
            }
            for (int e = 0; e <= math.max(0, f.etages); e++)
            {
                string etage = e == 0 ? "rdc" : "etage"; if (o.poses.Exists(q => Dit(kit.Piece(q.piece).nom, etage + "_poteau"))) continue; // ses murs ont leurs propres poteaux
                float y = e == 0 ? 0 : KitDeMontagne.RDC + KitDeMontagne.PLANCHER + (e - 1) * (KitDeMontagne.ETAGE + KitDeMontagne.PLANCHER), h = e == 0 ? KitDeMontagne.RDC : KitDeMontagne.ETAGE;
                for (int k = 0; k <= rangs; k++)
                {
                    float retrait = k == 0 ? 0.36f : k == rangs ? -0.36f : 0, le = k * T * s; float3 a = f.pignonSurRue ? new float3(0, y, zt + le + retrait) : new float3(f.largeur - le - retrait, y, zt), b = f.pignonSurRue ? new float3(0, y + h, zt + le) : new float3(f.largeur - le, y + h, zt);
                    o.poses.Add(new Pose { piece = kit.Rang("portique_" + etage + "_" + portee), ou = a, angle = angle, echelle = new float3(large, 1, 1) });
                    if (k < rangs) o.poses.Add(new Pose { piece = kit.Rang("solivage_" + portee), ou = b, angle = angle, echelle = new float3(large, 1, s) });
                }
            }
            return (o, p, u, t);
        }

        // Une maison est creuse, et le soleil bas passerait d'une fente à l'autre : deux cloisons en croix l'arrêtent, du sol au
        // faîte. On ne les voit pas ; elles gardent leur forme la plus simple. Celle qui suit la profondeur laisse sa place à l'échoppe.
        const byte CLOISON = 2; // leur recul, qu'aucune autre pièce d'une maison n'a
        static void Cloisonner(Chantier c, string style, float[] y, float yt, float zt)
        {
            const float ECHOPPE = 2.4f, RETRAIT = 0.3f; float W = c.W, D = c.D, milieu = (zt + D) / 2; int travees = c.f.pignonSurRue ? c.nx : c.nz; float portee = c.f.pignonSurRue ? W : D - zt;
            for (int s = 0; s < y.Length; s++)
            {
                string piece = (s == 0 ? "rdc" : "etage") + "_enduit_plein";
                c.Poser(piece, new float3(0, y[s], milieu), 0, new float3(W / T, 1, 1), default, CLOISON);
                c.Poser(piece, new float3(W / 2, y[s], D - RETRAIT), math.PI / 2, new float3((D - RETRAIT - ECHOPPE) / T, 1, 1), default, CLOISON);
            }
            c.Poser("pignon_" + style + "_" + travees, c.f.pignonSurRue ? new float3(0, yt, milieu) : new float3(W / 2, yt, zt), c.f.pignonSurRue ? 0 : -math.PI / 2, new float3(portee / (travees * T), 1, 1), default, CLOISON);
        }

        // Une porte au premier étage, au droit d'un palier : la travée où il arrive redevient un mur plein. `loin`, en mètres depuis
        // le début de la face.
        static void PercerUnePorte(Chantier c, Face face, float y, float zf, float loin, ref Random r)
        {
            var (o, angle, n, s) = c.Cadre(face, y, zf); int q = math.clamp((int)math.floor(loin / (T * s)), 0, n - 1);
            float3 le = new float3(math.cos(angle), 0, -math.sin(angle)), bas = o + le * (q * T * s), haut = o + le * ((q + 1) * T * s);
            for (int i = 0; i < c.m.poses.Count; i++)
            {
                var p = c.m.poses[i]; var piece = c.kit.Piece(p.piece);
                if (piece.travees != 1 || !piece.nom.StartsWith("etage_", StringComparison.Ordinal) || math.abs(p.ou.y - y) > 0.01f) continue;
                if (math.distance(p.ou, bas) > 0.02f && !(p.echelle.x < 0 && math.distance(p.ou, haut) < 0.02f)) continue;
                string[] mots = piece.nom.Split('_'); string matiere = mots[1] == "pierre" ? "pierre_enduite" : mots[1];
                p.piece = c.kit.Rang(Percer(ref r, c.kit, "etage", matiere, q, 0, false)); c.m.poses[i] = p;
            }
            c.Entre("porte_d_etage", face, y, zf, q + 0.5f);
        }

        // Vrai si une maison de cette profondeur a quelque chose contre son mur du fond : sa cour commence plus loin.
        public static bool Adossee(KitCharge kit, MaisonComposee m, float profondeur) => m.poses.Exists(p => { string n = kit.Piece(p.piece).nom; return p.ou.z > profondeur - 0.5f && (n.StartsWith("appentis", StringComparison.Ordinal) || n.StartsWith("galerie", StringComparison.Ordinal) || n.StartsWith("tourelle", StringComparison.Ordinal) || n == "escalier_bois"); });

        // Ce qui s'adosse à la maison du côté de sa cour : un appentis, une galerie sous l'égout, l'escalier de l'étage. Leurs
        // tirages sont à eux : ils ne changent rien au reste de la maison.
        static void Adosser(Chantier c, int n, float[] y, float[] zf)
        {
            var f = c.f; var r = new Random(math.max(1u, f.graine * 1597334677u + (uint)f.niveau)); var glisse = c.glisse; c.glisse = default;
            bool galerie = f.dosVisible && !f.pignonSurRue && n > 1 && f.niveau > 1 && r.NextFloat() < 0.6f;
            if (galerie)
            {
                int k = c.Cadre(Face.Fond, 0, 0).n;
                for (int q = 0; q < k; q++) c.Travee("galerie", Face.Fond, y[n - 1], 0, q);
                c.Entre("galerie_bout", Face.Fond, y[n - 1], 0, 0.02f); c.Entre("galerie_bout", Face.Fond, y[n - 1], 0, k - 0.02f);
                PercerUnePorte(c, Face.Fond, y[n - 1], 0, c.W * 0.35f, ref r);
                if (n == 2 && c.W > 6.2f) c.Poser("escalier_bois", new float3(5.3f, 0, c.D + 0.98f), math.PI, new float3(-1, 1, 1));
            }
            else if (f.dosVisible && c.W > 4.6f && r.NextFloat() < (f.niveau == 1 ? 0.7f : f.niveau == 2 ? 0.5f : 0.25f))
                c.Poser(f.niveau == 1 ? "appentis_chaume" : "appentis_bardeaux", new float3(c.W - r.NextFloat(0.3f, math.max(0.31f, c.W - 3.3f)), 0, c.D + 0.02f), math.PI);
            // Une galerie de bois sous l'égout, du côté de la rue, là où aucune enseigne ne pend.
            if (!f.pignonSurRue && n > 1 && f.niveau == 2 && !(f.usage == UsageDeMaison.Echoppe && n == 2) && r.NextFloat() < 0.3f)
            {
                int s = n - 1, k = c.nx; for (int q = 0; q < k; q++) c.Travee("galerie", Face.Avant, y[s], zf[s], q);
                c.Entre("galerie_bout", Face.Avant, y[s], zf[s], 0.02f); c.Entre("galerie_bout", Face.Avant, y[s], zf[s], k - 0.02f); PercerUnePorte(c, Face.Avant, y[s], zf[s], c.W * r.NextFloat(0.3f, 0.7f), ref r);
            }
            // Un pignon sans voisin porte l'escalier de l'étage.
            bool gauche = f.voisinGauche <= 0, droite = f.voisinDroit <= 0;
            if ((gauche || droite) && n > 1 && f.niveau < 3 && c.D > 7 && r.NextFloat() < 0.35f)
            {
                bool g = gauche && (!droite || r.NextBool());
                if (g) { c.Poser("escalier_bois", new float3(-0.02f, 0, c.D - 0.6f), math.PI / 2); PercerUnePorte(c, Face.Gauche, y[1], zf[1], 4.85f, ref r); }
                else { c.Poser("escalier_bois", new float3(c.W + 0.02f, 0, 1.2f), -math.PI / 2); PercerUnePorte(c, Face.Droite, y[1], zf[1], 5.45f - zf[1], ref r); }
            }
            c.glisse = glisse;
        }

        // Ce qui dit une maison qui compte : une tourelle d'escalier contre son mur du fond, plus haute que son égout ; une guette accrochée
        // à l'angle libre de sa façade. Les pièces rondes ne s'étirent pas.
        const float RAYON_DE_TOURELLE = 1.15f, RAYON_DE_GUETTE = 0.89f;
        static void Flanquer(Chantier c, string couverture, int n, float[] y, float[] zf, ref Random r)
        {
            var f = c.f; var g = Genre(f.classe); if (f.niveau < 2 || n < 2) return; string toit = couverture == "ardoise" ? "ardoise" : "tuiles"; float rare = f.niveau == 3 ? 1 : 0.14f, guette = r.NextFloat(), tourelle = r.NextFloat(), cote = r.NextFloat();
            bool gauche = f.voisinGauche <= 0, droite = f.voisinDroit <= 0;
            if ((gauche || droite) && guette < g.guettes * rare)
            {
                bool g0 = gauche && (!droite || cote < 0.5f); int s = n - 1; c.Poser("guette_" + toit, new float3(g0 ? 0 : c.W, y[s] - KitDeMontagne.PLANCHER, zf[s]), g0 ? math.PI / 4 : -math.PI / 4);
            }
            if (!f.dosVisible || tourelle >= g.tourelles * rare) return;
            // Derrière, rien d'autre ne s'adosse là où elle monte.
            float x = cote < 0.5f ? RAYON_DE_TOURELLE + 0.25f : c.W - RAYON_DE_TOURELLE - 0.25f; var ou = new float3(x, 0, c.D + 0.45f);
            c.m.poses.RemoveAll(p => { string nom = c.kit.Piece(p.piece).nom; return p.ou.z > c.D - 0.01f && (nom.StartsWith("appentis", StringComparison.Ordinal) || nom.StartsWith("galerie", StringComparison.Ordinal) || nom == "escalier_bois" || nom == "porte_d_etage"); });
            c.Poser("tourelle_rdc", ou, math.PI); for (int s = 1; s < n; s++) c.Poser("tourelle_etage", ou + new float3(0, y[s], 0), math.PI + s * 0.7f);
            float haut = y[n - 1] + KitDeMontagne.ETAGE + KitDeMontagne.PLANCHER; c.Poser("tourelle_etage", ou + new float3(0, haut, 0), math.PI - 0.5f); c.Poser("tourelle_toit_" + toit, ou + new float3(0, haut + KitDeMontagne.ETAGE + KitDeMontagne.PLANCHER, 0));
        }

        const int MARCHES = 5; // le plus haut perron du kit
        public const int ENSEIGNES = 11; // une planche nue et dix métiers peints
        static void Abords(Chantier c, int n, float[] y, float[] zf)
        {
            ref Random r = ref c.r; var f = c.f; float3 porte = c.m.porte;
            // Le perron rattrape le terrain devant la porte. Sa dernière marche sort de terre d'au moins cinq centimètres : plus basse,
            // elle affleurerait et le sol la découperait.
            float creux = -math.lerp(f.sol.x, f.sol.y, math.saturate(porte.x / c.W));
            int marches = math.min(MARCHES, (int)math.floor((creux - 0.05f) / 0.17f));
            if (marches > 0) c.Poser("perron_" + marches, new float3(porte.x, 0, 0));
            bool abrite = n > 1 && zf[1] < -0.01f;
            if (!abrite && f.niveau > 1 && r.NextFloat() < 0.5f) c.Poser("auvent", new float3(porte.x, 2.92f, zf[0] - 0.02f));
            c.m.enseigne = f.usage == UsageDeMaison.Echoppe && n > 1 ? new float3(math.clamp(porte.x + (porte.x < c.W / 2 ? 1.1f : -1.1f), 0.4f, c.W - 0.4f), y[1] + 0.75f, zf[1] - 0.05f) : new float3(float.NaN);
            int metier = f.enseigne >= 0 ? f.enseigne : (int)((f.graine * 2654435761u >> 16) % ENSEIGNES);
            if (f.usage == UsageDeMaison.Echoppe && n > 1) c.Poser(metier == 0 ? "enseigne" : "enseigne_" + (metier - 1), c.m.enseigne);
            if (f.niveau > 1 && r.NextFloat() < 0.4f) c.Poser("lanterne", new float3(porte.x + (porte.x < c.W / 2 ? 0.86f : -0.86f), 2.35f, zf[0] - 0.05f));
        }

        // Ce qu'une classe donne à ses maisons : la teinte de ses enduits, de ses torchis et de ses toiles ; ses bois peints, et combien
        // de maisons en ont ; la part des toits de tuiles ; celle des maisons riches à guette et à tourelle.
        sealed class GenreDeMaison { public Color32[] enduits = ENDUITS, torchis = TORCHIS, bois = BOIS, peints = PEINTS, toiles = TOILES; public float peint = 0.06f, tuiles = 0.35f, guettes = 0.25f, tourelles = 0.25f; }
        static readonly Color32[] ENDUITS = { Rvb(214, 207, 193), Rvb(207, 196, 174), Rvb(199, 182, 152), Rvb(192, 170, 150), Rvb(179, 176, 168), Rvb(206, 189, 156), Rvb(186, 158, 130), Rvb(200, 196, 185) };
        static readonly Color32[] TORCHIS = { Rvb(176, 148, 112), Rvb(196, 172, 134), Rvb(158, 128, 96), Rvb(188, 152, 118), Rvb(170, 152, 126) };
        static readonly Color32[] BOIS = { Rvb(78, 66, 57), Rvb(98, 88, 78), Rvb(86, 66, 55), Rvb(107, 93, 77), Rvb(66, 58, 52) };
        static readonly Color32[] PEINTS = { Rvb(122, 52, 40), Rvb(104, 44, 36), Rvb(68, 84, 62), Rvb(74, 90, 104), Rvb(146, 104, 54), Rvb(50, 44, 40) }; // sang de bœuf, vert, bleu de guède, ocre, goudron
        static readonly Color32[] TOILES = { Rvb(152, 130, 102), Rvb(116, 76, 64), Rvb(88, 93, 100), Rvb(166, 152, 124), Rvb(102, 104, 82) };
        static readonly GenreDeMaison SANS_CLASSE = new GenreDeMaison(), BRUT = new GenreDeMaison { peint = 0 }; // on peint une façade, jamais une clôture ni un garde-corps
        static readonly Dictionary<string, GenreDeMaison> GENRES = new Dictionary<string, GenreDeMaison>(StringComparer.Ordinal)
        {
            ["nobles"] = new GenreDeMaison { enduits = new[] { Rvb(226, 220, 206), Rvb(218, 208, 188), Rvb(208, 200, 184), Rvb(220, 204, 172) }, peint = 0.3f, peints = new[] { Rvb(104, 44, 36), Rvb(74, 90, 104) }, tuiles = 0.3f, guettes = 0.75f, tourelles = 0.85f },
            ["marchands"] = new GenreDeMaison
            {
                enduits = new[] { Rvb(214, 176, 112), Rvb(208, 156, 132), Rvb(222, 190, 128), Rvb(194, 134, 112), Rvb(166, 176, 180), Rvb(176, 184, 158), Rvb(224, 210, 178), Rvb(212, 190, 150), Rvb(218, 200, 176) },
                peint = 0.42f, toiles = new[] { Rvb(152, 54, 44), Rvb(60, 80, 114), Rvb(180, 134, 62), Rvb(80, 98, 68), Rvb(180, 166, 138) }, tuiles = 0.68f, guettes = 0.5f, tourelles = 0.4f,
            },
            ["clercs"] = new GenreDeMaison { enduits = new[] { Rvb(218, 212, 200), Rvb(208, 202, 188), Rvb(198, 190, 172), Rvb(212, 204, 180) }, peint = 0.1f, tuiles = 0.5f, guettes = 0.2f, tourelles = 0.35f },
            ["artisans"] = new GenreDeMaison { enduits = new[] { Rvb(206, 182, 142), Rvb(196, 164, 126), Rvb(206, 190, 162), Rvb(190, 172, 150), Rvb(200, 152, 120), Rvb(184, 176, 156) }, peint = 0.18f, tuiles = 0.4f, guettes = 0.2f, tourelles = 0.12f },
            ["tanneurs"] = new GenreDeMaison { enduits = new[] { Rvb(174, 156, 132), Rvb(162, 148, 128), Rvb(184, 162, 134), Rvb(152, 138, 120) }, torchis = new[] { Rvb(160, 132, 100), Rvb(146, 122, 94), Rvb(172, 148, 116) }, bois = new[] { Rvb(66, 56, 48), Rvb(78, 66, 57), Rvb(88, 74, 62) }, tuiles = 0.16f, guettes = 0, tourelles = 0 },
            ["petites gens"] = new GenreDeMaison { enduits = new[] { Rvb(178, 160, 134), Rvb(166, 150, 128), Rvb(188, 170, 142) }, torchis = new[] { Rvb(158, 128, 96), Rvb(146, 122, 94), Rvb(170, 146, 114), Rvb(180, 156, 122) }, bois = new[] { Rvb(98, 88, 78), Rvb(107, 96, 84), Rvb(88, 78, 68) }, peint = 0, tuiles = 0.08f, guettes = 0, tourelles = 0 },
            ["paysans"] = new GenreDeMaison { enduits = new[] { Rvb(198, 182, 152), Rvb(188, 168, 136), Rvb(208, 196, 172) }, peint = 0.02f, tuiles = 0.05f, guettes = 0, tourelles = 0 },
        };
        static GenreDeMaison Genre(string classe) => classe != null && GENRES.TryGetValue(classe, out var g) ? g : SANS_CLASSE;
        public static IEnumerable<string> Classes => GENRES.Keys;
        static readonly Color32[] TUILES = { Rvb(150, 88, 62), Rvb(134, 76, 58), Rvb(162, 104, 74), Rvb(122, 82, 66), Rvb(144, 98, 78), Rvb(158, 92, 60) };
        static readonly Color32[] JUTES = { Rvb(158, 138, 108), Rvb(142, 126, 104), Rvb(170, 152, 124) };
        static Color32 Rvb(byte r, byte g, byte b) => new Color32(r, g, b, 255);

        // Une teinte par matière. Une matière neutre prend une vraie couleur ; une autre garde la sienne, à peine déplacée
        // autour de 188, le milieu exact en valeurs d'écran.
        static Color32[] Teinter(MatieresDeMontagne matieres, int niveau, ref Random r, GenreDeMaison g = null)
        {
            g = g ?? SANS_CLASSE;
            var teintes = new Color32[matieres.couches.Length];
            Color32 bois = Varier(niveau > 1 && r.NextFloat() < g.peint ? g.peints[r.NextInt(0, g.peints.Length)] : g.bois[r.NextInt(0, g.bois.Length)], ref r, 0.12f), enduit = Varier(g.enduits[r.NextInt(0, g.enduits.Length)], ref r, 0.06f);
            for (int i = 0; i < teintes.Length; i++)
                switch (matieres.couches[i].id)
                {
                    case "enduit": teintes[i] = enduit; break;
                    case "torchis": teintes[i] = Varier(g.torchis[(r.state >> 9) % (uint)g.torchis.Length], ref r, 0.12f); break;
                    case "poutre": case "planches": case "rondins": teintes[i] = bois; break;
                    case "pierre_taille": teintes[i] = Varier(Rvb(176, 168, 152), ref r, 0.06f); break;
                    case "rempart": teintes[i] = Varier(Rvb(178, 187, 206), ref r, 0.05f); break; // le calcaire gris du pays
                    case "toile": teintes[i] = Varier(g.toiles[r.NextInt(0, g.toiles.Length)], ref r, 0.1f); break;
                    case "tuiles": teintes[i] = Varier(TUILES[r.NextInt(0, TUILES.Length)], ref r, 0.1f); break;
                    default: teintes[i] = Varier(Rvb(188, 188, 188), ref r, 0.08f); break;
                }
            return teintes;
        }

        static Color32 Varier(Color32 c, ref Random r, float e)
        {
            float v = 1 + r.NextFloat(-e, e), chaud = r.NextFloat(-e, e) * 0.35f;
            byte B(float x) => (byte)math.clamp(x, 0, 255);
            return new Color32(B(c.r * v * (1 + chaud)), B(c.g * v), B(c.b * v * (1 - chaud)), 255);
        }
    }
}
