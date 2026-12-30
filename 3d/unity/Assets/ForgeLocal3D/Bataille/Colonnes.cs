using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Le chemin de chaque troupe dans une place : par où elle est venue, par où elle va. Sa file l'épouse de la tête à la queue, au lieu de couper à travers les maisons. Le monde dit où est
    // son milieu à chaque pas ; entre deux pas, il suit les rues.
    public sealed class Colonnes
    {
        const float DERRIERE = 34, MEMOIRE = 90, DEVANT = 30; // ce qu'on montre du chemin derrière sa queue, pour ceux qui traînent ; ce qu'on en retient ; ce qu'on en prévoit
        sealed class Fil
        {
            public List<float2> derriere = new List<float2>(), etape = new List<float2>(), devant = new List<float2>(); // du milieu vers la queue ; du milieu d'un pas à celui du suivant ; de là vers la tête
            public float longueur; public int ordre; public bool parLeMur, dansLaPlace, versLeMur;
        }
        readonly Film film; readonly PlaceDeCombat place; readonly Fil[] fils; int fait = -1; readonly List<float2> brouillon = new List<float2>();
        public Func<int, int, float2?> But = (troupe, pas) => null; // où l'ordre qu'elle suit mène cette troupe, quand on le sait : la tête de la file y va d'avance

        public Colonnes(Film film, PlaceDeCombat place) { this.film = film; this.place = place; fils = new Fil[film.Bataille.Troupes.Length]; for (int i = 0; i < fils.Length; i++) fils[i] = new Fil(); }

        // Vrai quand cette troupe marche en file dans la place à cet intervalle, ou qu'elle y entre. Celle qui vient de prendre un mur a encore, dans la rue, ceux qui la suivent.
        public bool EnFile(int i) => fils[i].dansLaPlace; public bool Trace(int i) => fils[i].dansLaPlace || fils[i].versLeMur;
        public float Longueur(int i) => fils[i].longueur; // ce que son milieu parcourt pendant l'intervalle
        public bool ParLeMur(int i) => fils[i].parLeMur; // elle y est entrée par-dessus un pan
        public int Ordre(int i) => fils[i].ordre;        // change quand elle fait demi-tour : ses rangs se refont

        // Prépare l'intervalle qui part du pas `k`. Un film pris en route se refait depuis son début.
        public void Preparer(int k)
        {
            if (k < fait) { fait = -1; for (int i = 0; i < fils.Length; i++) fils[i] = new Fil(); }
            for (; fait < k; fait++) for (int i = 0; i < fils.Length; i++) Avancer(fils[i], i, fait + 1);
        }

        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);
        static float Longueur(List<float2> fil) { float l = 0; for (int k = 1; k < fil.Count; k++) l += math.distance(fil[k - 1], fil[k]); return l; }
        static float2 Premier(List<float2> fil) { for (int k = 1; k < fil.Count; k++) if (math.distance(fil[0], fil[k]) > 0.3f) return math.normalize(fil[k] - fil[0]); return 0; }
        static void Joindre(List<float2> fil, float2 p) { if (fil.Count == 0 || math.distance(fil[fil.Count - 1], p) > 0.05f) fil.Add(p); }
        static void Couper(List<float2> fil, float longueur) { float l = 0; for (int k = 1; k < fil.Count; k++) { float d = math.distance(fil[k - 1], fil[k]); if (l + d >= longueur) { fil[k] = math.lerp(fil[k - 1], fil[k], (longueur - l) / d); fil.RemoveRange(k + 1, fil.Count - k - 1); return; } l += d; } }

        static bool Escalade(in EtatDeTroupe e) => e.Lieu == LieuDeTroupe.Dehors && e.Echelles > 0 && e.Pan >= 0;
        static bool Dedans(in EtatDeTroupe e) => e.Lieu == LieuDeTroupe.Dedans && e.Voie >= 0;

        void Avancer(Fil f, int i, int k)
        {
            int suivant = math.min(k + 1, film.Dernier); var a = film.Pas(k).Troupes[i]; var b = film.Pas(suivant).Troupes[i]; float2 ici = P(a.Place), la = P(b.Place), face = math.normalizesafe(P(b.Face), new float2(0, 1)); var prevu = f.devant;
            // Ce qu'elle vient de faire passe derrière elle.
            if (k > 0 && f.etape.Count > 0) { var d = new List<float2>(); for (int j = f.etape.Count - 1; j >= 0; j--) Joindre(d, f.etape[j]); for (int j = 0; j < f.derriere.Count; j++) Joindre(d, f.derriere[j]); Couper(d, MEMOIRE); f.derriere = d; }
            f.etape = new List<float2>(); f.devant = new List<float2>();

            // Elle prend un mur : sa file la mène jusqu'au pied du pan, et ceux qui traînent la suivront encore.
            if (b.Lieu == LieuDeTroupe.Mur && b.Pan >= 0 && place.Pans[b.Pan] is Montagne.PanDeMur garde && (Dedans(a) || f.versLeMur && a.Lieu == LieuDeTroupe.Mur && a.Pan == b.Pan))
            {
                f.dansLaPlace = false; f.parLeMur = false; if (a.Lieu == LieuDeTroupe.Mur) { Joindre(f.etape, f.derriere.Count > 0 ? f.derriere[0] : ici); f.longueur = 0; f.devant.Add(f.etape[0]); return; }
                f.versLeMur = true; float2 au = garde.Ou(math.clamp(math.dot(la - garde.a, garde.Sens), garde.debut, garde.Fin), 6); var pied = place.Voirie.Pres(au); if (place.Voirie.Aller(a.Voie, ici, pied.voie, au, f.etape) < 0) Joindre(f.etape, au); if (f.derriere.Count == 0) f.derriere.Add(ici); f.longueur = Longueur(f.etape); f.devant.Add(f.etape[f.etape.Count - 1]); return;
            }
            f.versLeMur = false;

            // Au pied de ses échelles, elle se rassemble de l'autre côté du mur, dans la rue qui le longe.
            if (Escalade(b) && !Dedans(a)) { Rassembler(f, b.Pan); return; }
            if (Dedans(b) && (Escalade(a) || f.parLeMur && !Dedans(a))) { Rassembler(f, a.Pan >= 0 ? a.Pan : math.max(0, b.Pan)); ici = f.derriere[0]; f.parLeMur = true; }
            else if (!Dedans(b)) f.parLeMur = false;

            f.dansLaPlace = Dedans(a) || Dedans(b); if (b.Lieu == LieuDeTroupe.Mur && !Dedans(a)) f.dansLaPlace = false;
            if (!f.dansLaPlace) { Joindre(f.etape, ici); Joindre(f.etape, la); if (f.etape.Count == 1) f.etape.Add(la); if (f.derriere.Count == 0 || a.Lieu == LieuDeTroupe.Mur) { f.derriere = new List<float2> { ici }; } f.longueur = Longueur(f.etape); return; }

            // Descendue d'un mur, elle part de son pied ; au premier pas, de là où elle se tient.
            if (a.Lieu == LieuDeTroupe.Mur && a.Pan >= 0 && place.Pans[a.Pan] is Montagne.PanDeMur m) { var q = m.Ou(math.clamp(math.dot(ici - m.a, m.Sens), m.debut, m.Fin), 6); ici = q; f.derriere = new List<float2> { q }; } else if (f.derriere.Count == 0) f.derriere = new List<float2> { ici };
            if (!f.parLeMur || Dedans(a)) Etape(f.etape, a, ici, b, la, suivant); else Joindre(f.etape, ici); if (f.etape.Count == 0) f.etape.Add(ici); f.longueur = Longueur(f.etape);

            // Demi-tour : ce qui était devant elle est derrière, et ses derniers rangs vont les premiers.
            float2 va = f.longueur > 0.4f ? Premier(f.etape) : 0, vient = Premier(f.derriere); int voie = Dedans(b) ? b.Voie : a.Voie; float2 fin = f.etape[f.etape.Count - 1];
            bool demiTour = math.lengthsq(vient) > 0.5f && (math.lengthsq(va) > 0.5f ? math.dot(va, vient) > 0.72f : math.dot(face, vient) > 0.55f && (prevu.Count < 2 || math.dot(face, Premier(prevu)) < 0));
            if (demiTour) { var d = new List<float2> { f.derriere[0] }; foreach (var p in prevu) Joindre(d, p); var reste = f.derriere; f.derriere = d; f.ordre++; if (math.lengthsq(va) < 0.5f) { f.devant = new List<float2>(reste); f.devant[0] = fin; } }
            if (Longueur(f.derriere) < 12 && Dedans(a)) { float2 sens = math.lengthsq(va) > 0.5f ? -va : -face; var d = new List<float2>(); place.Voirie.Prolonger(a.Voie, f.derriere[0], sens, DERRIERE, d); if (d.Count > 1) f.derriere = d; }

            // Devant : ce que le film sait déjà de la suite, puis où mène son ordre, puis tout droit.
            if (f.devant.Count == 0) f.devant.Add(fin); var s = b; float2 ou = fin;
            for (int j = suivant; j < film.Dernier && Longueur(f.devant) < DEVANT; j++)
            {
                var n = film.Pas(j + 1).Troupes[i]; if (!Dedans(s) || !Dedans(n)) break; brouillon.Clear(); Etape(brouillon, s, ou, n, P(n.Place), j + 1); float2 d = Premier(brouillon), avant = Dernier(f.devant.Count > 1 ? f.devant : f.etape); if (math.lengthsq(d) > 0.5f && math.dot(d, avant) < -0.6f) break; foreach (var p in brouillon) Joindre(f.devant, p); s = n; ou = P(n.Place);
            }
            if (Dedans(s) && Longueur(f.devant) < DEVANT && But(i, suivant) is float2 but) { var pres = place.Voirie.Pres(but); brouillon.Clear(); if (place.Voirie.Aller(s.Voie, f.devant[f.devant.Count - 1], pres.voie, but, brouillon) > 0) { float2 d = Premier(brouillon), avant = Dernier(f.devant.Count > 1 ? f.devant : f.etape); if (math.dot(d, avant) > -0.6f) foreach (var p in brouillon) Joindre(f.devant, p); } }
            float manque = DEVANT - Longueur(f.devant); if (manque > 1)
            {
                float2 bout = f.devant[f.devant.Count - 1], vers = Dernier(f.devant.Count > 1 ? f.devant : f.etape); if (math.lengthsq(vers) < 0.5f) vers = face; var pres = place.Voirie.Pres(bout, Longueur(f.devant) < 0.5f ? voie : -1); brouillon.Clear(); if (pres.voie >= 0) place.Voirie.Prolonger(pres.voie, bout, vers, manque, brouillon); foreach (var p in brouillon) Joindre(f.devant, p);
            }
            Couper(f.devant, DEVANT + 6);
        }
        static float2 Dernier(List<float2> fil) { for (int k = fil.Count - 2; k >= 0; k--) if (math.distance(fil[k], fil[fil.Count - 1]) > 0.3f) return math.normalize(fil[fil.Count - 1] - fil[k]); return 0; }

        // La rue qui longe ce mur, de part et d'autre du pied du pan.
        void Rassembler(Fil f, int pan)
        {
            var m = place.Pans[pan]; f.dansLaPlace = true; f.parLeMur = true; if (m == null) return; var pres = place.Voirie.Pres(m.Ou(m.Longueur / 2, 6)); float2 noeud = place.Voirie.Ou(pres.voie, pres.s);
            f.derriere = new List<float2>(); place.Voirie.Prolonger(pres.voie, noeud, -m.Sens, DERRIERE, f.derriere); if (f.derriere.Count == 0) f.derriere.Add(noeud); f.etape = new List<float2> { noeud }; f.longueur = 0; f.devant = new List<float2>(); place.Voirie.Prolonger(pres.voie, noeud, m.Sens, DEVANT, f.devant); if (f.devant.Count == 0) f.devant.Add(noeud);
        }

        // D'un pas à l'autre : par les rues, et par la porte ou la brèche la plus proche quand elle entre ou sort.
        void Etape(List<float2> fil, in EtatDeTroupe a, float2 ici, in EtatDeTroupe b, float2 la, int pas)
        {
            bool da = Dedans(a) || a.Lieu == LieuDeTroupe.Mur, db = Dedans(b) || b.Lieu == LieuDeTroupe.Mur; int Voie(in EtatDeTroupe e, float2 p) => Dedans(e) ? e.Voie : place.Voirie.Pres(p).voie; Joindre(fil, ici);
            if (da && db) { if (place.Voirie.Aller(Voie(a, ici), ici, Voie(b, la), la, fil) < 0) Joindre(fil, la); return; }
            if (!da && !db) { Joindre(fil, la); return; }
            // On passe par l'ouverture qui fait le chemin le plus court.
            var etat = film.Pas(pas).Place; List<float2> mieux = null; float court = float.MaxValue; if (etat != null) foreach (var e in place.Entrees(etat))
            {
                var rue = new List<float2>(); float2 dedans = da ? ici : la; int voie = da ? Voie(a, ici) : Voie(b, la); var pres = place.Voirie.Pres(e.dedans); float l = place.Voirie.Aller(voie, dedans, pres.voie, e.dedans, rue); if (l < 0) continue; Joindre(rue, e.dedans); Joindre(rue, (e.dedans + e.dehors) / 2); Joindre(rue, e.dehors); l += math.distance(e.dehors, da ? la : ici); if (l >= court) continue; court = l; mieux = rue; if (!da) rue.Reverse();
            }
            if (mieux != null) foreach (var p in mieux) Joindre(fil, p); Joindre(fil, la);
        }

        // Écrit dans `points` le chemin d'une file de tant de mètres, de la queue à la tête, à cette part de l'intervalle : ses points, et ce qu'on a de place de part et d'autre. `milieu` : à combien
        // du premier point se tient le milieu de la troupe ; `centre`, où il est. Rend leur nombre.
        public int Tracer(int i, float part, float profondeur, in PlaceFoulee foulee, float3[] points, out float milieu, out float2 centre)
        {
            var f = fils[i]; float fait = f.longueur * math.saturate(part), l = 0; int coupe = 0; centre = f.etape[0]; brouillon.Clear(); for (; coupe + 1 < f.etape.Count; coupe++) { float d = math.distance(f.etape[coupe], f.etape[coupe + 1]); if (l + d >= fait) { centre = math.lerp(f.etape[coupe], f.etape[coupe + 1], d < 1e-4f ? 0 : (fait - l) / d); break; } l += d; centre = f.etape[coupe + 1]; }
            // De la queue au milieu, puis du milieu à la tête.
            var arriere = new List<float2> { centre }; for (int k = math.min(coupe, f.etape.Count - 1); k >= 0; k--) Joindre(arriere, f.etape[k]); foreach (var p in f.derriere) Joindre(arriere, p); Couper(arriere, profondeur / 2 + DERRIERE); for (int k = arriere.Count - 1; k >= 0; k--) brouillon.Add(arriere[k]); milieu = Longueur(arriere); int moitie = brouillon.Count - 1;
            var avant = new List<float2> { centre }; for (int k = coupe + 1; k < f.etape.Count; k++) Joindre(avant, f.etape[k]); foreach (var p in f.devant) Joindre(avant, p); Couper(avant, profondeur / 2 + 1.5f); for (int k = 1; k < avant.Count; k++) brouillon.Add(avant[k]);
            // Trop de points : ceux qui plient le moins s'en vont, jamais celui du milieu.
            while (brouillon.Count > points.Length) { int moins = -1; float pli = float.MaxValue; for (int k = 1; k + 1 < brouillon.Count; k++) { if (k == moitie) continue; float2 u = brouillon[k + 1] - brouillon[k - 1]; float w = math.length(u), e = w < 1e-3f ? 0 : math.abs(u.x * (brouillon[k].y - brouillon[k - 1].y) - u.y * (brouillon[k].x - brouillon[k - 1].x)) / w; if (e < pli) { pli = e; moins = k; } } if (moins < 0) break; brouillon.RemoveAt(moins); if (moins < moitie) moitie--; }
            milieu = 0; for (int k = 1; k <= moitie; k++) milieu += math.distance(brouillon[k - 1], brouillon[k]);
            for (int k = 0; k < brouillon.Count; k++) { float loin = foulee.Loin(brouillon[k], out _); points[k] = new float3(brouillon[k], loin >= PlaceFoulee.PORTEE - 0.05f ? 12 : math.max(0.35f, loin - 0.3f)); } return brouillon.Count;
        }
    }
}
