using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Ce qu'un assaut ajoute à la mise en scène : les files dans les rues, les murs qu'on garnit, les échelles qu'une troupe dresse, le bélier qu'elle pousse. Le monde dit qui est où, combien
    // d'échelles sont posées, combien d'hommes ont passé ; ici on leur donne une place et un moment.
    public sealed class AssautEnScene
    {
        public const float ENTRE_ECHELLES = 4; const float LEVER_S = 5.2f, POUSSER = 1.1f; const int POUSSEURS = 14; // `metres_par_echelle` de data/bataille.toml ; ce que dure le lever d'une échelle ; à quelle allure un bélier s'écarte ; combien le poussent
        const float SERRES = 0.95f, ENTRE_TROUPES = 2.5f, DE_BIAIS = 12; // d'un homme à l'autre dans une brèche ; de la dernière place d'une troupe à la première de celle qui attend derrière, et de combien elle est de côté, au plus
        public const float DEMI_BELIER = 3.4f;

        public sealed class Belier { public int troupe, porte; public float2 ou, vers; public bool frappe, laisse; public float range; } // `frappe` : il bat sa porte ; `laisse` : la porte est tombée, on l'a poussé de côté
        struct Dressees { public int pan, premiere, nombre; }

        public readonly PlaceDeCombat Place; public readonly List<Belier> Beliers = new List<Belier>(); public readonly List<(int rampe, int troupe, double quand)> Echelles = new List<(int, int, double)>();
        readonly Film film; readonly Colonnes colonnes; readonly Seuils seuils; readonly Seuil[] postes; readonly (int front, float fond)[] serres; readonly TroupeDeBataille[] troupes; readonly Dressees[] dressees; readonly bool[] assaillant; readonly float3[] points = new float3[CheminDeTroupe.POINTS]; double instant;

        public AssautEnScene(Film film, PlaceDeCombat place)
        {
            this.film = film; Place = place; troupes = film.Bataille.Troupes; dressees = new Dressees[troupes.Length]; for (int i = 0; i < dressees.Length; i++) dressees[i].pan = -1; assaillant = troupes.Select(t => film.Bataille.Camps[t.Camp].Assaillant).ToArray(); colonnes = new Colonnes(film, place) { But = Destination }; seuils = new Seuils(film, place, assaillant); postes = new Seuil[troupes.Length]; serres = new (int, float)[troupes.Length]; place.Coucher();
        }

        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);

        // L'ordre qu'une troupe suit à ce pas ; nul si elle n'en a reçu aucun.
        // Vrai quand cette troupe va au mur ses échelles à l'épaule : on le lui a ordonné, et rien ne l'en a détournée, ni la peur ni un autre ordre.
        public bool AuxEchelles(int troupe, in TroupeAuFilm v) => v.hommes > 0 && v.lieu == LieuDeTroupe.Dehors && v.attitude != Attitude.Deroute && v.attitude != Attitude.Partie && v.attitude != Attitude.Retiree && OrdreDe(troupe, film.Intervalle)?.Ordre == OrdreDeTroupe.ESCALADER;
        public OrdreInscrit OrdreDe(int troupe, int pas) { for (int k = film.Ordres.Count - 1; k >= 0; k--) { var o = film.Ordres[k]; if (o.Troupe == troupe && o.Pas <= pas) return o; } return null; }
        float2? Destination(int troupe, int pas)
        {
            var o = OrdreDe(troupe, pas); if (o == null) return null; if (o.Vers != null) return P(o.Vers.Value); if (o.Cible < 0) return null;
            if (o.Ordre == OrdreDeTroupe.GARNIR || o.Ordre == OrdreDeTroupe.ESCALADER) return Place.Pans[o.Cible] is PanDeMur p ? p.Ou(p.Longueur / 2, 6) : (float2?)null; if (o.Ordre == OrdreDeTroupe.ENFONCER) return null; return o.Cible < troupes.Length ? P(film.Pas(math.min(pas, film.Dernier)).Troupes[o.Cible].Place) : (float2?)null;
        }
        // La porte que cette troupe bat au bélier à ce pas, −1 sinon : une troupe par porte, et la porte tient encore.
        int PorteBattue(int troupe, int pas)
        {
            var etat = film.Pas(pas); if (etat.Place == null || !assaillant[troupe] || etat.Troupes[troupe].Lieu != LieuDeTroupe.Dehors) return -1; var a = etat.Troupes[troupe].Attitude; if (a == Attitude.Deroute || a == Attitude.Partie) return -1; var o = OrdreDe(troupe, pas); if (o == null || o.Ordre != OrdreDeTroupe.ENFONCER) return -1;
            for (int i = 0; i < troupe; i++) if (OrdreDe(i, pas) is OrdreInscrit q && q.Ordre == OrdreDeTroupe.ENFONCER && q.Cible == o.Cible && etat.Troupes[i].Hommes > 0) return -1; return Tient(etat.Place, o.Cible) ? o.Cible : -1;
        }
        static bool Tient(EtatDePlace etat, int porte) => Array.IndexOf(etat.Ouvertes, porte) < 0 && !etat.Degats.Any(d => !d.EstUnPan && d.Rang == porte && d.Reste <= 0);

        // Prend l'assaut où il en est : ce qui a été dressé avant tient déjà debout, ce qu'on dresse à cet instant est encore à terre.
        public void Reprendre(int k0) { Place.Coucher(); Echelles.Clear(); Beliers.Clear(); for (int i = 0; i < dressees.Length; i++) dressees[i] = new Dressees { pan = -1 }; for (int k = 0; k <= k0; k++) Dresser(k, -1e3); Dresser(math.min(k0 + 1, film.Dernier), k0 * (double)film.PasS); for (int k = 0; k <= k0; k++) Pousser(k); colonnes.Preparer(math.max(0, k0)); Array.Clear(postes, 0, postes.Length); seuils.Preparer(math.max(0, k0)); instant = k0 * (double)film.PasS; Lever(instant, 0); }

        // Avant l'intervalle qui part du pas `k` : les échelles qu'on y pose, le chemin de chacune.
        public void Preparer(int k) { Dresser(math.min(k + 1, film.Dernier), k * (double)film.PasS); Pousser(k); colonnes.Preparer(k); seuils.Preparer(k); }

        void Dresser(int k, double quand)
        {
            var etat = film.Pas(k); for (int i = 0; i < troupes.Length; i++)
            {
                var e = etat.Troupes[i]; if (e.Echelles <= 0 || e.Pan < 0 || e.Lieu != LieuDeTroupe.Dehors || dressees[i].pan == e.Pan && dressees[i].nombre > 0) continue; var p = Place.Pans[e.Pan]; if (p == null) continue;
                float milieu = math.dot(P(e.Place) - p.a, p.Sens); int premiere = Place.Rampes, n = 0; float avant = float.MinValue;
                for (int l = 0; l < e.Echelles; l++)
                {
                    // Chacune à un créneau, de gauche à droite pour qui regarde le mur ; pas là où une autre s'appuie déjà.
                    float s = Place.Creneau(e.Pan, milieu + (l - (e.Echelles - 1) / 2f) * ENTRE_ECHELLES); if (s <= avant + 0.5f) s = Place.Creneau(e.Pan, avant + p.pas / 2); if (s <= avant + 0.5f) break; int r = Place.Dresser(e.Pan, s); if (r < 0) break; avant = s; n++; Echelles.Add((r, i, quand + 0.35 * l));
                }
                dressees[i] = new Dressees { pan = e.Pan, premiere = premiere, nombre = n };
            }
        }

        void Pousser(int k)
        {
            foreach (var b in Beliers) if (!b.laisse && (PorteBattue(b.troupe, k) != b.porte)) { b.frappe = false; b.laisse = true; }
            for (int i = 0; i < troupes.Length; i++) { int porte = PorteBattue(i, k); if (porte >= 0 && Place.Portes[porte] != null && !Beliers.Any(b => b.troupe == i && b.porte == porte && !b.laisse)) { Beliers.RemoveAll(b => b.porte == porte && b.laisse); Beliers.Add(new Belier { troupe = i, porte = porte }); Rouler(Beliers[Beliers.Count - 1], P(film.Pas(k).Troupes[i].Place), P(film.Pas(k).Troupes[i].Face)); } }
        }

        // Le seuil d'une porte : là où ses vantaux ferment le passage, du côté de la campagne.
        float2 Seuil(int porte) => Place.Portes[porte].Milieu + Place.Portes[porte].Dehors * Ouvrages.PORTE_PROFONDE / 2;
        void Rouler(Belier b, float2 centre, float2 face)
        {
            var porte = Place.Portes[b.porte]; float2 bout = Seuil(b.porte) + porte.Dehors * (DEMI_BELIER + 0.02f); float d = math.distance(centre, porte.Milieu), t = math.smoothstep(34, 7, d); b.ou = math.lerp(centre, bout, t); float2 allant = math.normalizesafe(bout - centre, -porte.Dehors); if (math.distance(bout, centre) < 3) allant = -porte.Dehors; b.vers = math.normalizesafe(math.lerp(allant, -porte.Dehors, t), -porte.Dehors); b.frappe = t > 0.97f;
        }

        // Les échelles montent contre le mur, le bélier suit sa troupe.
        public void Lever(double temps, float duree)
        {
            instant = temps; foreach (var (rampe, _, quand) in Echelles) Place.Lever(rampe, math.saturate((float)(temps - quand) / LEVER_S));
            foreach (var b in Beliers) if (b.laisse && b.range < 9) { float pas = math.min(POUSSER * duree, 9 - b.range); b.range += pas; float2 cote = Rangs.Droite(b.vers) * ((b.troupe & 1) * 2 - 1); b.ou += math.normalize(cote - 0.75f * b.vers) * pas; }
        }

        // Comment une troupe se range à cet instant. `t` : ce que la rase campagne en ferait.
        public TroupeEnMarche Ranger(int i, in TroupeAuFilm v, TroupeEnMarche t, HommesDeBataille hommes, IReadOnlyList<TroupeAuFilm> vues)
        {
            int n = math.max(1, hommes.Debout(i)); bool defend = !assaillant[i]; t.pan = t.franchi = t.grimpe = -1; t.dedans = defend || v.lieu != LieuDeTroupe.Dehors || colonnes.EnFile(i) && v.lieu == LieuDeTroupe.Dedans; t.ordre = colonnes.Ordre(i); t.chemin = i * CheminDeTroupe.POINTS;
            if (defend) t.arriere = math.normalizesafe(P(Place.Lue.Refuge) - v.centre, -v.face); else t.arriere = math.normalizesafe(v.centre - P(Place.Lue.Coeur), -v.face);
            if (colonnes.Trace(i) || v.echelles > 0) { t.bornes = colonnes.Tracer(i, film.Part, v.profondeur, Place.Foulee, points, out t.debutDuChemin, out var centre); hommes.Tracer(i, points, t.bornes); t.allure = film.Temps >= film.Fin ? 0 : colonnes.Longueur(i) / film.PasS; if (colonnes.EnFile(i) && v.echelles == 0) t.centre = centre; }
            var d = dressees[i]; if (d.pan >= 0 && (v.echelles > 0 || colonnes.ParLeMur(i))) { t.premiere = d.premiere; t.dressees = d.nombre; }

            if (v.lieu == LieuDeTroupe.Mur && v.pan >= 0 && Place.Pans[v.pan] is PanDeMur mur)
            {
                float large = math.min(math.max(4, v.front), mur.Fin - mur.debut); t.disposition = Disposition.Mur; t.pan = v.pan; t.files = n <= large / 1.35f ? n : math.clamp((n + 1) / 2, 1, math.max(1, (int)(large / 0.62f))); t.espacement = large / t.files; return t;
            }
            if (v.echelles > 0 && v.pan >= 0 && d.pan == v.pan && d.nombre > 0) { t.disposition = Disposition.Echelles; t.pan = t.franchi = v.pan; t.echelles = t.files = d.nombre; t.passes = v.passes; t.elan = 0; return t; }
            if (seuils.De(i) is Seuil s)
            {
                // De part et d'autre de l'ouverture, ses hommes se serrent là où il y a la place, et la ligne va et vient avec ce que chacun perd.
                var e = s.Entree; t.vers = defend ? -e.vers : e.vers; if (postes[i] != s) { postes[i] = s; serres[i] = hommes.Poster(i, Place.Foulee.ville, e.ligne, t.vers, e.demi, math.min(t.espacement, SERRES), math.min(t.ecart, SERRES + 0.1f)); }
                t.disposition = Disposition.Passage; t.premiere = hommes.Premier(i); t.files = math.min(serres[i].front, n); t.engin = e.ligne + e.vers * s.Recul(film.Part); t.ordre = -1 - 2 * e.rang - (e.breche ? 1 : 0); return t;
            }
            postes[i] = null;
            if (colonnes.EnFile(i))
            {
                t.disposition = Disposition.File; if (colonnes.ParLeMur(i)) t.franchi = d.pan; t.files = math.clamp(t.files, 3, n); int rangs = Rangs.Nombre(n, t.files); t.ecart = math.clamp(rangs > 1 ? v.profondeur / (rangs - 1) : t.ecart, 0.68f, t.ecart);
                if (v.attitude == Attitude.Melee && v.cible >= 0 && vues[v.cible].lieu == LieuDeTroupe.Mur && vues[v.cible].pan >= 0 && Place.Pans[vues[v.cible].pan] is PanDeMur tenu && math.distance(tenu.Ou(tenu.Longueur / 2, 3), t.centre) < 45) t.grimpe = vues[v.cible].pan; return t;
            }
            foreach (var b in Beliers) if (b.troupe == i && !b.laisse && v.attitude != Attitude.Deroute)
            {
                Rouler(b, v.centre, v.face); t.disposition = Disposition.Belier; t.pousseurs = math.min(POUSSEURS, n); t.engin = b.ou; t.vers = b.vers; t.files = math.max(1, math.min(t.files, 14)); float profond = (Rangs.Nombre(math.max(1, n - t.pousseurs), t.files) - 1) * t.ecart; t.centre = b.ou - b.vers * (DEMI_BELIER + 1.6f + profond / 2); return t;
            }
            t.disposition = Disposition.Bloc; t.centre = Reculer(v.centre, v.profondeur, v.lieu); int rang = seuils.Rang(i, out var ouverture); if (rang > 0) Attendre(ref t, rang, ouverture, v.profondeur, vues); return t;
        }

        // Celles qui attendent leur tour devant une ouverture lui font face l'une derrière l'autre, toutes derrière ceux qui s'y pressent : au monde, leurs rectangles s'y recouvrent.
        void Attendre(ref TroupeEnMarche t, int rang, Seuil s, float profondeur, IReadOnlyList<TroupeAuFilm> vues)
        {
            float fond = serres[s.Dehors[0]].fond + ENTRE_TROUPES + profondeur / 2; for (int j = 1; j < rang; j++) fond += vues[s.Dehors[j]].profondeur + ENTRE_TROUPES;
            t.face = s.Entree.vers; float2 droite = Rangs.Droite(t.face); t.centre = s.Entree.ligne + droite * math.clamp(math.dot(t.centre - s.Entree.ligne, droite), -DE_BIAIS, DE_BIAIS) - t.face * fond;
        }

        // Un homme tombé avant qu'on arrive, entre le pas `k` et le suivant, là où sa troupe se battait alors : sur son mur, au pied de ses échelles, dans sa rue, dans la brèche.
        public void Gesir(int i, int k, float2 local, float cap, HommesDeBataille hommes)
        {
            var e = film.Pas(k + 1).Troupes[i];
            if (e.Lieu == LieuDeTroupe.Mur && e.Pan >= 0 && Place.Pans[e.Pan] is PanDeMur p) { var r = Place.Ronde(e.Pan); float s = math.clamp(math.dot(P(e.Place) - p.a, p.Sens) + local.x, r.debut + 0.4f, r.fin - 0.4f); bool tombe = r.perce && math.abs(s - r.milieu) < r.breche; hommes.Gesir(i, r.Ou(s, tombe ? local.y : 1.1f), tombe ? cap : math.atan2(r.sens.x, r.sens.y) + (cap < 0 ? math.PI : 0), tombe ? -1 : e.Pan); return; }
            float2 face = math.normalizesafe(P(e.Face), new float2(0, 1)), ou = Rangs.AuMonde(local, P(e.Place), face);
            if (seuils.Alors(i, k) is Seuil la) { float2 vers = assaillant[i] ? la.Entree.vers : -la.Entree.vers; float x = math.frac(math.abs(local.x) * 1.7f) * 2 - 1, z = math.frac(math.abs(local.y) * 2.3f); ou = la.Entree.ligne + Rangs.Droite(vers) * (x * la.Entree.demi) - vers * (z * z * 5); }
            else if (e.Lieu == LieuDeTroupe.Dedans && e.Voie >= 0) { var pres = Place.Voirie.Pres(ou, e.Voie); float2 q = Place.Voirie.Ou(e.Voie, pres.s); ou = q + math.normalizesafe(ou - q) * math.min(pres.loin, Place.Voirie.Largeur(e.Voie) * 0.4f); }
            else if (e.Lieu == LieuDeTroupe.Dehors) ou = Rangs.AuMonde(local, Reculer(P(e.Place), e.Profondeur, e.Lieu), face); var f = Place.Foulee; float loin = f.Loin(ou, out var dehors); if (loin < 0.5f) ou += dehors * (0.5f - loin); hommes.Gesir(i, ou, cap);
        }

        // Devant un mur, le premier rang s'arrête à son pied : le monde ne connaît que le milieu de la troupe.
        float2 Reculer(float2 centre, float profondeur, LieuDeTroupe lieu)
        {
            if (lieu != LieuDeTroupe.Dehors) return centre; foreach (var p in Place.Pans) { if (p == null) continue; float2 e = centre - p.a; float s = math.dot(e, p.Sens), z = math.dot(e, p.Dedans); if (s > -6 && s < p.Longueur + 6 && z < 1.5f && z > -profondeur / 2 - 1.4f) centre -= p.Dedans * (z + profondeur / 2 + 1.4f); } return centre;
        }

        // Où en est le balancier d'un bélier, de 0, ramené en arrière, à 1, contre la porte.
        const double BALANCE = 2.7; // un coup toutes les tant de secondes
        public static int Coups(double temps, int porte) => (int)math.floor(temps / BALANCE + porte * 0.37);
        public static float Balancier(double temps, int porte) { float x = (float)math.frac(temps / BALANCE + porte * 0.37); return x < 0.72f ? 1 - math.smoothstep(0, 1, x / 0.72f) : math.pow((x - 0.72f) / 0.28f, 2); }
    }
}
