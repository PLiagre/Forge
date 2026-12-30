using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ce qui n'est pas une maison : l'enceinte, les tours, la porte, le logis seigneurial, le donjon, la chapelle, le pont, les
    // murs de terrasse, les clôtures et les bâtiments communs. Chacun se compose du même kit et se fond de la même façon. Un
    // ouvrage a son repère : x le long de sa façade, y vers le haut depuis son sol, z vers le fond.
    public static class Ouvrages
    {
        const float T = KitDeMontagne.TRAVEE, N = 3.0f;                         // la travée, le niveau de forteresse
        public const float COURTINE = 3, CHEMIN = 7.2f, EPAISSEUR = 1.8f;       // les mêmes que `forteresse.py`
        public const float RAYON_DE_TOUR = 21f / (2 * math.PI), RAYON_DE_GROSSE_TOUR = 30f / (2 * math.PI);
        public const float ARCHE = 10, TERRASSE = 1.5f;

        // Un ouvrage en cours de composition.
        public sealed class Composeur
        {
            public readonly KitCharge kit; public readonly MaisonComposee m = new MaisonComposee(); public Random r; public readonly uint graine;
            public float3 origine; public float tour; // là où les pièces suivantes se posent, pour assembler plusieurs corps

            public Composeur(KitCharge kit, uint graine, int niveau = 3)
            {
                this.kit = kit ?? throw new ArgumentNullException(nameof(kit)); this.graine = graine; r = new Random(math.max(1u, graine * 2654435761u));
                m.teintes = CompositionDeMaison.TeindreUnOuvrage(kit.Matieres, niveau, ref r); m.hasard = (byte)r.NextInt(0, 256);
                m.gauchissement = new Gauchissement { faite = new float2(0, 1), mur = 1, sommet = 1 }; m.enseigne = new float3(float.NaN);
                m.emprise = new float4(-1, -1, 1, 1);
            }

            public void Poser(string piece, float3 ou, float angle = 0, float3? echelle = null, float2 glisse = default, int recul = 0, bool mural = false, float pente = 0)
            {
                math.sincos(tour, out float s, out float c);
                m.poses.Add(new Pose { piece = kit.Rang(piece), ou = origine + new float3(ou.x * c + ou.z * s, ou.y, -ou.x * s + ou.z * c), angle = tour + angle, echelle = echelle ?? new float3(1), glisse = glisse, recul = (byte)recul, mural = (byte)(mural ? 1 : 0), pente = pente });
            }

            public MaisonComposee Finir(float4 emprise, float mur, float faite) { m.emprise = emprise; m.hauteurDuMur = mur; m.hauteurDuFaite = faite; return m; }
        }

        // ---------- L'enceinte ----------

        // Un pan de courtine droit, de `modules` fois trois mètres. `pas(k)` donne la hauteur du module k : la courtine descend une
        // pente par ressauts, comme on la bâtissait.
        // `premier` : le rang de son premier module, quand elle n'est qu'un bout d'une plus longue.
        public static MaisonComposee Courtine(KitCharge kit, int modules, uint graine, Func<int, float> pas, bool hourdee = false, int premier = 0)
        {
            var p = new Composeur(kit, graine); for (int k = 0; k < modules; k++) p.Poser(Module(premier + k, hourdee), new float3(k * COURTINE, pas(k), 0));
            return p.Finir(new float4(0, 0, modules * COURTINE, EPAISSEUR), CHEMIN, CHEMIN + 2);
        }
        static string Module(int k, bool hourdee) => "courtine_" + (hourdee ? "hourd" : k % 4 == 2 ? "contrefort" : k % 3 == 1 ? "archere" : "plein");

        // La même, percée : le module `gauche` et le module `droite` sont rompus du côté de la brèche, et rien ne tient entre eux. Hors du
        // pan, ils n'y sont pas.
        public static MaisonComposee CourtineBrisee(KitCharge kit, int modules, uint graine, Func<int, float> pas, bool hourdee, int gauche, int droite)
        {
            var p = new Composeur(kit, graine); for (int k = 0; k < modules; k++) if (k <= gauche || k >= droite) p.Poser(k == gauche && kit.Connait("courtine_brisee_g") ? "courtine_brisee_g" : k == droite && kit.Connait("courtine_brisee_d") ? "courtine_brisee_d" : Module(k, hourdee), new float3(k * COURTINE, pas(k), 0));
            // On passe entre les deux moignons : chacun n'arrête que jusqu'au milieu de son module rompu.
            p.m.pleins = new[] { new float4(0, 0, math.max(0, gauche + 0.45f) * COURTINE, EPAISSEUR), new float4(math.min(modules, droite + 0.55f) * COURTINE, 0, modules * COURTINE, EPAISSEUR) };
            return p.Finir(new float4(0, 0, modules * COURTINE, EPAISSEUR), CHEMIN, CHEMIN + 2);
        }

        // Le pilier rond qui ferme l'angle de deux courtines, quand aucune tour ne le tient encore. Son couronnement suit leur chemin
        // de ronde.
        public static MaisonComposee Pilier(KitCharge kit, uint graine)
        {
            const float R = 0.44f, H = CHEMIN / (2 * N); var p = new Composeur(kit, graine); var e = new float3(R, H, R);
            p.Poser("tour_pied", float3.zero, 0, e); p.Poser("tour_plein", new float3(0, N * H, 0), 0.7f, e); p.Poser("tour_couronne", new float3(0, 2 * N * H, 0), 0, new float3(R, 1, R));
            float r = RAYON_DE_TOUR * R; return p.Finir(new float4(-r, -r, r, r), CHEMIN, CHEMIN + 2.2f);
        }

        public static MaisonComposee TourRonde(KitCharge kit, uint graine, int etages, bool grosse, bool toit)
        {
            var p = new Composeur(kit, graine); float r = grosse ? RAYON_DE_GROSSE_TOUR : RAYON_DE_TOUR;
            float faite = EleverTourRonde(p, float3.zero, 0, etages, grosse, toit);
            return p.Finir(new float4(-r, -r, r, r), etages * N, faite);
        }

        // Une tour ronde centrée en `ou` ; `angle` tourne ses archères vers le dehors. Rend la hauteur de son sommet.
        static float EleverTourRonde(Composeur p, float3 ou, float angle, int etages, bool grosse, bool toit)
        {
            string nom = grosse ? "grosse_tour_" : "tour_";
            p.Poser(nom + "pied", ou, angle);
            for (int k = 1; k < etages; k++)
                p.Poser(nom + (k == etages - 1 ? "fenetre" : k % 2 == 1 ? "archere" : "plein"), ou + new float3(0, k * N, 0), angle + k * 0.7f);
            p.Poser(nom + "couronne", ou + new float3(0, etages * N, 0), angle);
            if (toit) p.Poser(nom + "toit", ou + new float3(0, etages * N, 0), angle);
            return ou.y + etages * N + (toit ? 2.1f + 2.3f * (grosse ? RAYON_DE_GROSSE_TOUR : RAYON_DE_TOUR) : 2.2f);
        }

        public const float LEVEE = 1.9f, DU_MUR = 0.7f; // d'un plancher d'échafaudage au suivant, comme `chantier.py` ; du mur au milieu d'un plancher

        // Un rang d'échafaudage devant un mur : `o` en est le pied gauche vu du dehors, `angle` celui d'une façade de ce côté. `haut` : la
        // hauteur du mur à cette distance de `o` ; `sol` : celle du terrain sous un point. Les planchers se comptent depuis le haut, et
        // les perches descendent dans la terre. `gene` : rien ne se dresse là.
        public static void Echafauder(Composeur p, float3 o, float angle, float longueur, Func<float, float> haut, Func<float3, float> sol, Func<float3, bool> gene = null, bool ferme = true)
        {
            int n = math.max(1, (int)math.round(longueur / T)); float s = longueur / (n * T); float3 le = new float3(math.cos(angle), 0, -math.sin(angle)), dehors = new float3(-math.sin(angle), 0, -math.cos(angle)); int avant = 0; float faite = 0;
            void Fermer(float3 ou) { if (ferme) for (int e = 0; e < avant; e++) p.Poser("echafaudage_bout", new float3(ou.x, faite - (avant - e) * LEVEE, ou.z), angle, null, new float2(e, 0)); }
            for (int k = 0; k < n; k++)
            {
                float3 a = o + le * (k * T * s), b = o + le * ((k + 1) * T * s); float ici = haut((k + 0.5f) * T * s); int levees = gene != null && gene((a + b) / 2 + dehors * 0.7f) ? 0 : math.max(1, (int)math.ceil((ici - math.min(sol(a + dehors), sol(b + dehors)) - 0.3f) / LEVEE));
                if (levees < avant || faite != ici) Fermer(a);
                for (int e = 0; e < levees; e++) { p.Poser("echafaudage_" + ((k + e) & 1), new float3(a.x, ici - (levees - e) * LEVEE, a.z), angle, new float3(s, 1, 1), new float2(k * 0.7f, e * 1.3f)); float3 ou = (a + b) / 2 + dehors * DU_MUR; p.m.planchers.Add((new float3(ou.x, ici - (levees - 1 - e) * LEVEE, ou.z), -dehors.xz)); }
                avant = levees; faite = ici;
            }
            Fermer(o + le * longueur);
        }

        // L'échafaudage d'un ouvrage, sur ses quatre côtés, ou en couronne s'il est rond. Devant et derrière une porte il s'interrompt : on
        // y passe pendant qu'elle monte.
        public static void EchafauderAutour(Composeur p, MaisonComposee m, bool rond, float haut, Func<float3, float> sol, Func<float3, bool> gene)
        {
            float4 emprise = m.emprise;
            if (!rond)
            {
                float w = emprise.z - emprise.x, d = emprise.w - emprise.y; var ailleurs = gene; if (m.pleins != null) gene = q => q.x > m.pleins[0].z && q.x < m.pleins[1].x || ailleurs != null && ailleurs(q);
                for (int f = 0; f < 4; f++)
                    Echafauder(p, f == 0 ? new float3(emprise.x, 0, emprise.y) : f == 1 ? new float3(emprise.z, 0, emprise.y) : f == 2 ? new float3(emprise.z, 0, emprise.w) : new float3(emprise.x, 0, emprise.w), f == 0 ? 0 : f == 1 ? -math.PI / 2 : f == 2 ? math.PI : math.PI / 2, f % 2 == 0 ? w : d, _ => haut, sol, gene);
                return;
            }
            const float AVANCE = 1.15f; float r = (emprise.z - emprise.x) / 2 + 0.12f; int n = (int)math.ceil(2 * math.PI * (r + AVANCE) / (T * 1.12f)); float cote = 2 * (r + AVANCE) * math.tan(math.PI / n);
            for (int k = 0; k < n; k++) { float a = k * 2 * math.PI / n; math.sincos(a, out float s, out float c); Echafauder(p, new float3(-cote / 2 * c - r * s, 0, cote / 2 * s - r * c), a, cote, _ => haut, sol, gene, false); }
        }

        public enum Cote { Avant, Droite, Fond, Gauche }

        // Les quatre murs d'un corps droit de nx × nz travées et `etages` niveaux ; `percer` choisit la pièce d'une travée, vide
        // pour ne rien poser. Le pied descend sous le terrain.
        static void Murer(Composeur p, int nx, int nz, int etages, Func<Cote, int, int, string> percer, bool pied = true)
        {
            float w = nx * T, d = nz * T;
            for (int f = 0; f < 4; f++)
            {
                int n = f % 2 == 0 ? nx : nz; float angle = f == 0 ? 0 : f == 1 ? -math.PI / 2 : f == 2 ? math.PI : math.PI / 2;
                float3 o = f == 0 ? float3.zero : f == 1 ? new float3(w, 0, 0) : f == 2 ? new float3(w, 0, d) : new float3(0, 0, d), le = new float3(math.cos(angle), 0, -math.sin(angle));
                for (int k = 0; k < n; k++)
                {
                    if (pied) p.Poser("fort_pied_" + (k & 1), o + le * (k * T), angle);
                    for (int e = 0; e < etages; e++) { string piece = percer((Cote)f, k, e); if (!string.IsNullOrEmpty(piece)) p.Poser(piece, o + le * (k * T) + new float3(0, e * N, 0), angle); }
                }
                // L'angle à gauche de chaque face : sa chaîne de pierre, et son pied.
                if (pied) p.Poser("fort_pied_angle", o, angle);
                for (int e = 0; e < etages; e++) p.Poser("rdc_chaine_d_angle", o + new float3(0, e * N, 0), angle, null, default, 0);
            }
        }

        static void Couronner(Composeur p, int nx, int nz, float y)
        {
            float w = nx * T, d = nz * T;
            for (int f = 0; f < 4; f++)
            {
                int n = f % 2 == 0 ? nx : nz; float angle = f == 0 ? 0 : f == 1 ? -math.PI / 2 : f == 2 ? math.PI : math.PI / 2;
                float3 o = f == 0 ? new float3(0, y, 0) : f == 1 ? new float3(w, y, 0) : f == 2 ? new float3(w, y, d) : new float3(0, y, d), le = new float3(math.cos(angle), 0, -math.sin(angle));
                for (int k = 0; k < n; k++) p.Poser("fort_couronne", o + le * (k * T), angle);
                p.Poser("fort_couronne_angle", o, angle);
            }
        }

        static string Fort(string sorte, int k) => "fort_" + sorte + "_" + (k & 1);

        // Une tour carrée ou un donjon : des archères en bas, des baies en haut, un couronnement, un toit en pavillon.
        public static MaisonComposee TourCarree(KitCharge kit, uint graine, int travees, int etages, bool toit, bool guettes)
        {
            var p = new Composeur(kit, graine); var hasard = new Random(p.graine * 31 + 7); float w = travees * T, y = etages * N;
            var tirages = new float[4 * travees * etages]; for (int i = 0; i < tirages.Length; i++) tirages[i] = hasard.NextFloat();
            Murer(p, travees, travees, etages, (f, k, e) =>
            {
                float t = tirages[((int)f * travees + k) * etages + e]; bool milieu = k == travees / 2 || k == (travees - 1) / 2;
                if (e == 0) return milieu && t < 0.5f && k == travees / 2 ? Fort("archere", k) : Fort("plein", k);
                if (e == etages - 1) return milieu ? Fort(t < 0.6f ? "croisee" : "lancette", k) : Fort("plein", k);
                return Fort(t < 0.16f ? "archere" : t < 0.3f ? "lancette" : "plein", k);
            });
            Couronner(p, travees, travees, y);
            if (guettes) foreach (var c in new[] { new float2(0, 0), new float2(w, 0), new float2(w, w), new float2(0, w) }) p.Poser("echauguette", new float3(c.x, y + 0.3f, c.y), math.atan2(c.x - w / 2, c.y - w / 2) + math.PI);
            if (toit) p.Poser("pavillon_" + travees, new float3(w / 2, y, w / 2));
            return p.Finir(new float4(0, 0, w, w), y, y + (toit ? 1.5f + 1.2f * w : 2.2f));
        }

        public const float PORTE_LARGE = 5 * T, PORTE_PROFONDE = 4 * T; // le corps d'une porte
        // La porte : une tour de cinq travées sur quatre, percée de part en part, sa herse et ses vantaux ; deux tours rondes la
        // flanquent quand la place est forte. `vantaux` : faux quand ils se posent à part, parce qu'ils se ferment ou se brisent.
        public static MaisonComposee Porte(KitCharge kit, uint graine, int etages, bool flanquee, bool toit, bool vantaux = true)
        {
            const int nx = 5, nz = 4; var p = new Composeur(kit, graine); float w = nx * T, d = nz * T, y = etages * N;
            Murer(p, nx, nz, etages, (f, k, e) =>
            {
                bool passage = (f == Cote.Avant || f == Cote.Fond) && k >= 1 && k <= 3;
                if (passage && e < 2) return k == 1 && e == 0 ? "fort_porte" : null;
                if (e == etages - 1 && k % 2 == 1) return Fort(f == Cote.Avant ? "archere" : "croisee", k);
                return Fort(e == 1 && k == 1 ? "archere" : "plein", k);
            }, false);
            for (int f = 0; f < 4; f++)
            {
                int n = f % 2 == 0 ? nx : nz; float angle = f == 0 ? 0 : f == 1 ? -math.PI / 2 : f == 2 ? math.PI : math.PI / 2;
                float3 o = f == 0 ? float3.zero : f == 1 ? new float3(w, 0, 0) : f == 2 ? new float3(w, 0, d) : new float3(0, 0, d), le = new float3(math.cos(angle), 0, -math.sin(angle));
                for (int k = 0; k < n; k++) p.Poser("fort_pied_" + (k & 1), o + le * (k * T) - new float3(0, f % 2 == 0 && k >= 1 && k <= 3 ? 0.05f : 0, 0), angle);
                p.Poser("fort_pied_angle", o, angle);
            }
            if (vantaux) Vantaux(p, EtatDePorte.Ouverte); Couronner(p, nx, nz, y);
            if (toit) p.Poser("pavillon_5", new float3(w / 2, y, d / 2), 0, new float3(1, 0.85f, (nz * T - 0.7f) / (nx * T - 0.7f)));
            float faite = y + (toit ? 1.5f + 1.0f * w : 2.2f);
            if (flanquee) foreach (float x in new[] { -1.6f, w + 1.6f }) faite = math.max(faite, EleverTourRonde(p, new float3(x, 0, 1.0f), 0, etages, false, true));
            float r = flanquee ? 1.6f + RAYON_DE_TOUR : 0; float z0 = flanquee ? 1 - RAYON_DE_TOUR : 0; p.m.pleins = new[] { new float4(-r, z0, T, d), new float4(w - T, z0, w + r, d) }; // on passe entre ses deux murs
            return p.Finir(new float4(-r, z0, w + r, d), y, faite);
        }

        // Les vantaux des deux bouts de son passage, seuls, dans le repère de la porte.
        public static MaisonComposee Vantaux(KitCharge kit, uint graine, EtatDePorte etat)
        {
            var p = new Composeur(kit, graine); Vantaux(p, etat); p.m.pleins = etat == EtatDePorte.Close ? new[] { new float4(T, 2.4f, PORTE_LARGE - T, PORTE_PROFONDE - 2.4f) } : new float4[0]; return p.Finir(new float4(T, 0, PORTE_LARGE - T, PORTE_PROFONDE), 3, 3.4f);
        }
        static void Vantaux(Composeur p, EtatDePorte etat)
        {
            string piece = etat == EtatDePorte.Ouverte ? "fort_vantaux_ouverts" : etat == EtatDePorte.Close ? "fort_vantaux_clos" : "fort_vantaux_brises"; if (!p.kit.Connait(piece)) { p.Poser("tonneau", new float3(PORTE_LARGE / 2, -30, 2)); return; } p.Poser(piece, new float3(T, 0, 0)); p.Poser(piece, new float3(PORTE_LARGE - T, 0, PORTE_PROFONDE), math.PI);
        }

        // Le logis du seigneur : une longue salle de pierre à croisées, son toit d'ardoise entre deux pignons, ses souches, et une
        // tour d'escalier quand il grandit.
        public static MaisonComposee Logis(KitCharge kit, uint graine, int travees, int etages, bool tourelle)
        {
            const int nz = 5; var p = new Composeur(kit, graine); var hasard = new Random(p.graine * 17 + 3); float w = travees * T, d = nz * T, y = etages * N;
            int porte = hasard.NextInt(1, travees - 1); var grandes = new bool[travees]; for (int k = 0; k < travees; k++) grandes[k] = k % 2 == 1 || hasard.NextFloat() < 0.25f;
            Murer(p, travees, nz, etages, (f, k, e) =>
            {
                if (f == Cote.Avant && e == 0) return k == porte ? "rdc_moellons_porte_" + (k & 1) : Fort(grandes[k] ? "lancette" : "plein", k);
                if (f == Cote.Avant || f == Cote.Fond) return Fort(e > 0 && grandes[k] ? "croisee" : e == 0 && k % 4 == 1 ? "archere" : "plein", k);
                return Fort(e > 0 && k == nz / 2 ? "croisee" : "plein", k);
            });
            for (int k = 0; k < travees; k++) p.Poser("toit_ardoise_5_courant", new float3(w - k * T, y, 0), -math.PI / 2);
            p.Poser("toit_ardoise_5_avant", new float3(w, y, 0), -math.PI / 2); p.Poser("toit_ardoise_5_avant", new float3(0, y, d), math.PI / 2);
            p.Poser("pignon_rempart_5", new float3(w, y, 0), -math.PI / 2); p.Poser("pignon_rempart_5", new float3(0, y, d), math.PI / 2);
            float faite = y + CompositionDeMaison.HauteurDuToit(d, d / 2);
            for (int k = 0; k < math.max(1, travees / 4); k++)
            {
                float x = w * (k + 0.5f) / math.max(1, travees / 4); p.Poser("lucarne_ardoise", new float3(x + T, y + CompositionDeMaison.HauteurDuToit(d, 1.0f), 1.0f));
                p.Poser("cheminee_pierre", new float3(x, faite + 0.8f, d / 2 + 0.7f)); p.m.conduits.Add(new float3(x, faite + 1.1f, d / 2 + 0.7f));
            }
            if (tourelle) faite = math.max(faite, EleverTourRonde(p, new float3(w * 0.5f + T, 0, -1.2f), 0, etages + 1, false, true));
            p.m.porte = new float3((porte + 0.5f) * T, 0, 0);
            return p.Finir(new float4(0, 0, w, d), y, faite);
        }

        // La chapelle ou l'église : une façade à rose, `travees` de trois mètres, un chevet à trois pans, un clocheton.
        public static MaisonComposee Chapelle(KitCharge kit, uint graine, int travees, bool abside)
        {
            var p = new Composeur(kit, graine); const float w = 7.5f, h = 7.5f; float d = travees * 3;
            p.Poser("chapelle_facade", float3.zero); p.Poser("pignon_rempart_5", new float3(0, h, 0));
            for (int k = 0; k < travees; k++) { p.Poser("chapelle_travee", new float3(w, 0, k * 3), -math.PI / 2); p.Poser("chapelle_travee", new float3(0, 0, d - k * 3), math.PI / 2); }
            for (int k = 0; k < travees * 2; k++) p.Poser("toit_ardoise_5_courant", new float3(0, h, k * T));
            p.Poser("toit_ardoise_5_avant", new float3(0, h, 0));
            if (abside) p.Poser("chapelle_abside", new float3(0, 0, d)); else { p.Poser("toit_ardoise_5_avant", new float3(w, h, d), math.PI); p.Poser("pignon_rempart_5", new float3(w, h, d), math.PI); for (int k = 0; k < 5; k++) { p.Poser("fort_plein_" + (k & 1), new float3(w - k * T, 0, d), math.PI); p.Poser("fort_lancette_" + (k & 1), new float3(w - k * T, 3, d), math.PI); p.Poser("fort_plein_" + (k & 1), new float3(w - k * T, 4.5f, d + 0.004f), math.PI); } }
            float faite = h + CompositionDeMaison.HauteurDuToit(w, w / 2);
            p.Poser("clocheton", new float3(w / 2, faite, math.min(d - 1.5f, 3.0f)));
            p.m.porte = new float3(w / 2, 0, 0);
            return p.Finir(new float4(0, 0, w, d + (abside ? 2.9f : 0)), h, faite + 8);
        }

        // ---------- Le pont, les terrasses, les clôtures ----------

        public static MaisonComposee Pont(KitCharge kit, uint graine, int arches)
        {
            var p = new Composeur(kit, graine);
            for (int k = 0; k < arches; k++) p.Poser("pont_arche", new float3(k * ARCHE, 0, 0));
            p.m.pleins = new[] { new float4(0, -2.4f, arches * ARCHE, -2.05f), new float4(0, 2.05f, arches * ARCHE, 2.4f) }; // ses parapets
            return p.Finir(new float4(0, -2.4f, arches * ARCHE, 2.4f), 0, 1.1f);
        }

        // Un mur de terrasse de `travees` ; `haut(k)` est la terrasse qu'il tient à la travée k. `debut`, `fin` : un autre mur le
        // rejoint d'équerre à ce bout. `dallee` : un chemin dallé court derrière lui, là où la terre ne va pas jusqu'au mur.
        public static MaisonComposee Soutenement(KitCharge kit, int travees, uint graine, Func<int, float> haut, bool debut = false, bool fin = false, bool dallee = false)
        {
            var p = new Composeur(kit, graine, 2);
            for (int k = 0; k < travees; k++)
            {
                if (debut && k == 0) p.Poser("soutenement_coin", new float3(T, haut(k), 0), 0, new float3(-1, 1, 1));
                else p.Poser(fin && k == travees - 1 ? "soutenement_coin" : "soutenement_" + (k & 1), new float3(k * T, haut(k), 0));
                if (dallee) p.Poser("dalle_" + (k & 1), new float3(k * T, haut(k) - 0.06f, 0.3f), 0, new float3(1, 1, 1.5f));
            }
            return p.Finir(new float4(0, -0.6f, travees * T, 0.4f), 0, 0.1f);
        }

        // Une clôture de `travees` ; `sorte` : pieux, osier ou perches ; `entree`, la travée du portillon, −1 sans.
        public static MaisonComposee Cloture(KitCharge kit, string sorte, int travees, uint graine, int entree, Func<int, float> sol)
        {
            var p = new Composeur(kit, graine, 1);
            for (int k = 0; k < travees; k++)
                p.Poser(k == entree ? "portillon" : "cloture_" + sorte + "_" + ((k * 7 + (int)(graine % 5)) & 1), new float3(k * T, sol(k), 0));
            return p.Finir(new float4(0, -0.1f, travees * T, 0.1f), 1.2f, 1.4f);
        }

        // ---------- Les bâtiments communs ----------

        public static MaisonComposee Grenier(KitCharge kit, uint graine) => Seul(kit, "grenier", graine, new float4(-2.4f, -1.1f, 2.4f, 4.3f), 5.2f);
        public static MaisonComposee Four(KitCharge kit, uint graine)
        {
            var m = Seul(kit, "four", graine, new float4(-1.6f, -0.8f, 1.6f, 2.7f), 3.8f); m.conduits.Add(new float3(0, 3.9f, 1.2f)); return m;
        }
        public static MaisonComposee Seul(KitCharge kit, string piece, uint graine, float4 emprise, float haut)
        {
            var p = new Composeur(kit, graine, 1); p.Poser(piece, float3.zero); return p.Finir(emprise, haut * 0.6f, haut);
        }

        // Ce qu'un incendie laisse de cette maison : de pierre, de hauts pans rompus ; de pans de bois, son rez-de-chaussée et des poteaux
        // rongés ; de bois et de chaume, son pied et quelques poteaux. Au milieu, la charpente tombée, et la souche de ses cheminées.
        public static MaisonComposee Ruine(KitCharge kit, uint graine, FicheDeMaison f, MaisonComposee m)
        {
            var p = new Composeur(kit, graine, f.niveau); float w = f.largeur, d = f.profondeur;
            float Terrain(float x, float z) => math.lerp(math.lerp(f.sol.x, f.sol.y, math.saturate(x / w)), math.lerp(f.sol.z, f.sol.w, math.saturate(x / w)), math.saturate(z / d));
            void Pan(float3 a, float angle, float long_, bool rue)
            {
                int n = math.max(2, (int)math.round(long_ / T)); float e = long_ / (n * T); math.sincos(angle, out float s, out float c); var le = new float3(c, 0, -s);
                for (int k = 0; k < n; k++)
                {
                    float3 q = a + le * (k * T * e), milieu = q + le * (T * e / 2); bool coin = k == 0 || k == n - 1; int t = p.r.NextInt(0, 100); var glisse = new float2(k * T + angle * 3.1f, 0.4f * t);
                    if (Terrain(milieu.x, milieu.z) < -0.3f) p.Poser("soubassement_" + (k & 1), q, angle, new float3(e, 1, 1), glisse);
                    if (rue && math.abs(milieu.x - m.porte.x) < T * e * 0.55f) continue; // la porte reste ouverte
                    string mur = f.niveau >= 3 ? (coin ? "pan_rompu_0" : t < 32 ? "pan_rompu_1" : t < 72 ? "mur_rompu_1" : "mur_rompu_0") : f.niveau == 2 ? (coin && t < 60 || t < 14 ? "mur_rompu_" + (t & 1) : "muret_rompu_" + (t & 1)) : t < 62 ? "muret_rompu_0" : null;
                    if (mur != null) p.Poser(mur, q, angle, new float3(e, 1, 1), glisse);
                    if (f.niveau < 3 && p.r.NextInt(0, 100) < (coin ? 80 : 42)) p.Poser("poteau_brule_" + (t < 45 ? 1 : 0), q, angle + p.r.NextFloat(-0.5f, 0.5f), new float3(1, p.r.NextFloat(0.75f, 1.2f), 1), glisse);
                }
            }
            Pan(float3.zero, 0, w, true); Pan(new float3(w, 0, 0), -math.PI / 2, d, false); Pan(new float3(w, 0, d), math.PI, w, false); Pan(new float3(0, 0, d), math.PI / 2, d, false);
            int nx = math.max(1, (int)math.round(w / 3.1f)), nz = math.max(1, (int)math.round(d / 3.1f));
            for (int i = 0; i < nx; i++) for (int j = 0; j < nz; j++)
            {
                float x = (i + 0.5f + p.r.NextFloat(-0.16f, 0.16f)) * w / nx, z = (j + 0.5f + p.r.NextFloat(-0.16f, 0.16f)) * d / nz; float2 large = new float2(w / nx, d / nz) / 3.5f;
                p.Poser("decombres_" + (i + j * 2 + (int)(graine % 3)) % 3, new float3(x, math.max(Terrain(x, z), -0.7f) - 0.03f, z), p.r.NextInt(0, 4) * math.PI / 2, new float3(math.cmin(large) * 1.12f, f.niveau >= 2 ? 1.35f : 0.95f, math.cmin(large) * 1.12f), new float2(x, z) * 0.37f);
            }
            foreach (var q in m.conduits) { float x = math.clamp(q.x, 1.1f, math.max(1.1f, w - 1.1f)), z = math.clamp(q.z, 1.1f, math.max(1.1f, d - 1.1f)); p.Poser("souche", new float3(x, math.max(Terrain(x, z), -0.7f), z), p.r.NextInt(0, 4) * math.PI / 2, new float3(1, f.niveau >= 3 ? 1.3f : 1, 1)); }
            float haut = f.niveau >= 3 ? 3.4f : f.niveau == 2 ? 1.8f : 1.1f; return p.Finir(new float4(0, 0, w, d), haut, haut + 0.9f);
        }

        // La halle : quatre files de poteaux, un grand toit de bardeaux de neuf mètres de portée, `fermes` travées de trois mètres.
        public static MaisonComposee Halle(KitCharge kit, uint graine, int fermes)
        {
            const int portee = 6; var p = new Composeur(kit, graine, 2); float w = portee * T, d = fermes * 3, y = 3.72f; var poteaux = new List<float4>();
            for (int k = 0; k <= fermes; k++)
            {
                foreach (float x in new[] { 0.25f, w / 3, w * 2 / 3, w - 0.25f }) poteaux.Add(new float4(x - 0.16f, k * 3 - 0.16f, x + 0.16f, k * 3 + 0.16f));
                foreach (float x in new[] { 0.25f, w / 3, w * 2 / 3, w - 0.25f }) p.Poser("halle_poteau", new float3(x, 0, k * 3), 0, null, default, x > 1 && x < w - 1 ? 1 : 0);
                p.Poser("halle_ferme", new float3(0, 0, k * 3), 0, null, default, k == 0 || k == fermes ? 0 : 1);
                if (k < fermes) foreach (float x in new[] { 0.25f, w - 0.25f }) p.Poser("halle_sabliere", new float3(x, 0, k * 3));
            }
            for (int k = 0; k < fermes * 2; k++) { p.Poser("toit_bardeaux_6_courant", new float3(0, y, k * T)); p.Poser("halle_voliges", new float3(0, y, k * T)); } // on marche dessous : son envers se voit
            p.Poser("toit_bardeaux_6_avant", new float3(0, y, 0)); p.Poser("toit_bardeaux_6_avant", new float3(w, y, d), math.PI); p.m.pleins = poteaux.ToArray(); // ouverte de tous côtés
            return p.Finir(new float4(0, 0, w, d), y, y + CompositionDeMaison.HauteurDuToit(w, w / 2));
        }
    }
}
