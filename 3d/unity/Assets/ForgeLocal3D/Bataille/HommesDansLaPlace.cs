using System;
using Forge.Montagne;
using Forge.Pont;
using Unity.Collections;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Des hommes devant une ville et dedans : leur place sur un mur, à une échelle, autour d'un bélier, dans une brèche, dans la file d'une rue ; et par où chacun la rejoint, d'un niveau à l'autre, sans
    // traverser une maison. Qui tient un pan, qui passe, combien, quand : le monde l'a dit.
    public sealed partial class HommesDeBataille
    {
        const int SUR_L_ECHELLE = 4, SUR_L_ESCALIER = 5;    // combien se suivent sur une échelle, et sur un escalier dont on dispute le haut
        const float CORPS = 0.34f, EN_COURANT = 5.4f;       // la moitié d'un homme : il ne s'approche pas davantage d'un mur ; l'allure de qui sent le sien partir
        const float COUCHE_DE = 0.95f, COUCHE_A = 1.3f;     // où un homme tient couché, de la face d'un mur
        const float DEVANT_L_ECHELLE = 1.15f;               // d'où l'on attend son tour, du pied d'une échelle
        const float AU_PIED = 0.6f, D_EN_HAUT = 1;          // d'où l'on met le pied sur une rampe : d'en bas ; et d'un chemin de ronde, dont le bord reste à soixante-quinze centimètres du haut d'un escalier

        // Où un homme doit être : sa place, le niveau où elle est, ce qui la porte, vers où il regarde.
        struct But { public float2 ou; public float cap, s, cote, avancee; public Niveau niveau; public int appui; public bool dedans; }

        static float Cap(float2 d) => math.atan2(d.x, d.y);
        static float2 Ecarts(in Homme h, float desordre) => (new float2(Tirage(h.hasard, 1), Tirage(h.hasard, 2)) - 0.5f) * 2 * desordre; // une ligne d'hommes n'est jamais tirée au cordeau

        static But Viser(in Homme h, in TroupeEnMarche t, in PlaceFoulee f, NativeArray<float3> chemins, NativeArray<float3> postes)
        {
            int p = math.max(0, h.place), n = math.max(1, t.debout); float2 ecart = Ecarts(h, t.desordre);
            switch (t.disposition)
            {
                case Disposition.Mur: return AuMur(p, n, ecart, t, f);
                case Disposition.Passage: { float3 q = postes[t.premiere + p]; return new But { ou = t.engin + q.xy + ecart, cap = q.z, dedans = t.dedans }; }
                case Disposition.Echelles:
                {
                    // Chacun à son échelle : ceux qui ont passé se rangent dans la rue, quatre montent, les autres se pressent au pied. Une échelle n'avance pas du même pas que sa voisine ; aucune n'a fait passer quelqu'un avant que le monde en compte.
                    int l = p % t.echelles; float passe = t.passes / t.echelles, rang = p / t.echelles - passe - (Tirage((uint)(t.premiere + l + 1), 5) - 0.5f) * 0.9f * math.min(1, passe); if (rang < 0) return DansLaFile(Rangs.Place(p, math.max(1, (int)t.passes), 4, 0.95f, 1.05f) + ecart, t, chemins);
                    var e = f.rampes[t.premiere + l]; float2 dehors = math.normalizesafe(e.pied - e.haut); bool dressee = e.levee >= 1; if (dressee && rang < SUR_L_ECHELLE) return new But { ou = e.pied, cap = Cap(-dehors), niveau = Niveau.Rampe, appui = t.premiere + l, avancee = SurLEchelle(e, rang + (Tirage((uint)(t.premiere * 64 + p + 1), 6) - 0.5f) * 0.36f) };
                    int q = (int)rang - (dressee ? SUR_L_ECHELLE : 0), ligne = q / 4; return new But { ou = e.pied + dehors * (DEVANT_L_ECHELLE + ligne * 0.92f + ecart.y * 2) + Rangs.Droite(-dehors) * ((q % 4 - 1.5f) * 0.9f + ((ligne & 1) - 0.5f) * 0.4f + ecart.x * 2), cap = Cap(-dehors) };
                }
                case Disposition.Belier:
                {
                    float2 droite = Rangs.Droite(t.vers); if (p < t.pousseurs) { int cote = (p & 1) * 2 - 1; return new But { ou = t.engin + t.vers * (2.15f - p / 2 * 0.78f) + droite * cote * 0.98f, cap = Cap(t.vers) }; }
                    return new But { ou = Rangs.AuMonde(Rangs.Place(p - t.pousseurs, math.max(1, n - t.pousseurs), t.files, t.espacement, t.ecart) + ecart, t.centre, t.vers), cap = Cap(t.vers) };
                }
                case Disposition.File:
                {
                    // Sa tête monte prendre le mur d'où on la tient.
                    if (t.grimpe >= 0) { var r = f.rondes[t.grimpe]; int k = p % math.max(1, r.escaliers), rang = p / math.max(1, r.escaliers); if (r.escaliers > 0 && rang < SUR_L_ESCALIER) { var e = f.rampes[r.escalier + k]; return new But { ou = e.pied, cap = Cap(e.haut - e.pied), niveau = Niveau.Rampe, appui = r.escalier + k, avancee = math.saturate(1 - (0.3f + rang * 0.95f) / e.Longueur), dedans = true }; } }
                    return DansLaFile(Rangs.Place(p, n, t.files, t.espacement, t.ecart) + ecart, t, chemins);
                }
                default: return new But { ou = Rangs.AuMonde(Rangs.Place(p, n, t.files, t.espacement, t.ecart) + ecart, t.centre, t.face), cap = Cap(t.face), dedans = t.dedans };
            }
        }
        // Le premier n'a que la tête au créneau ; les autres suivent, à un homme l'un de l'autre.
        static float SurLEchelle(in Rampe e, float rang) => math.max(0.02f, Rampe.CRENEAU * (1 - (1.05f + rang * 1.7f) / math.max(4, e.Longueur)));

        static But DansLaFile(float2 local, in TroupeEnMarche t, NativeArray<float3> chemins)
        {
            if (t.bornes < 2) return new But { ou = Rangs.AuMonde(local, t.centre, t.face), cap = Cap(t.face), dedans = true }; float s = t.debutDuChemin + local.y; float2 ou = CheminDeTroupe.Placer(chemins, t.chemin, t.bornes, s, local.x, out float2 sens); return new But { ou = ou, cap = Cap(sens), s = s, cote = local.x, dedans = true };
        }

        // Deux rangs derrière les créneaux, de bout en bout de ce que la troupe garde ; les autres attendent au pied des escaliers.
        static But AuMur(int p, int n, float2 ecart, in TroupeEnMarche t, in PlaceFoulee f)
        {
            var r = f.rondes[t.pan]; float2 local = Rangs.Place(p, n, t.files, t.espacement, 1); int rang = p / t.files; float demi = math.min((r.fin - r.debut) / 2, t.files * t.espacement / 2), s = math.clamp(r.Vers(t.centre).x, r.debut + demi, r.fin - demi) - local.x + ecart.x;
            if (rang < 2) return new But { ou = r.Ou(Partager(r, s), rang == 0 ? Ronde.PARAPET + 0.1f : 1.34f), cap = Cap(-r.dedans), niveau = Niveau.Ronde, appui = t.pan, dedans = true };
            return new But { ou = r.Ou(math.clamp(s, r.debut, r.fin), 3.6f + (rang - 2) * 1.05f), cap = Cap(-r.dedans), dedans = true };
        }
        // Où l'on se tient sur un mur qui cède ou qui a cédé : chacun s'écarte du milieu sans dépasser son voisin.
        static float Partager(in Ronde r, float s)
        {
            s = math.clamp(s, r.debut + 0.25f, r.fin - 0.25f); if (!r.perce && !r.cede) return s; bool avant = s < r.milieu; float bout = avant ? r.debut + 0.25f : r.fin - 0.25f, bord = avant ? math.max(bout, r.milieu - r.breche) : math.min(bout, r.milieu + r.breche);
            return math.lerp(bout, bord, math.saturate((s - bout) / (r.milieu - bout)));
        }
        // Sur ce chemin de ronde, et pas au-dessus de sa brèche.
        static float Garder(in Ronde r, float s) { s = math.clamp(s, r.debut + 0.25f, r.fin - 0.25f); return r.perce && math.abs(s - r.milieu) < r.breche ? s < r.milieu ? math.max(r.debut, r.milieu - r.breche) : math.min(r.fin, r.milieu + r.breche) : s; }

        // Le milieu de ceux d'une troupe qui sont debout. Dans une ville, ce n'est pas toujours là où le monde met le sien.
        public float2 Milieu(int troupe) { float2 somme = 0; int n = Debout(troupe); for (int p = 0; p < n; p++) somme += tous[Homme(troupe, p)].ou; return somme / math.max(1, n); }

        // L'homme debout que montre un regard, parmi ces troupes : le premier qu'il touche, sinon celui qu'il frôle de plus près. −1, aucun. `sol` : l'altitude du terrain ; `jusque` : où le regard s'arrête.
        const float TOUCHE = 0.5f, FROLE = 0.8f, DE_LOIN = 0.01f, POITRINE = 1; // à combien de lui l'on touche un homme, à combien on le frôle, ce qui s'y ajoute par mètre de distance ; la hauteur où on le vise
        public int Sous(float3 oeil, float3 sens, Func<float, float, float> sol, Func<int, bool> compte, float jusque)
        {
            int trouve = -1; float mieux = float.MaxValue; float2 a = oeil.xz, d = sens.xz; float plat = math.length(d);
            for (int i = 0; i < troupes.Length; i++)
            {
                if (!compte(i)) continue; int n = Debout(i); for (int p = 0; p < n; p++)
                {
                    int k = Homme(i, p); var h = tous[k]; float2 e = h.ou - a; if (plat > 0.05f && math.abs(e.x * d.y - e.y * d.x) / plat > FROLE + DE_LOIN * (math.length(e) + 60)) continue; // vu de dessus, le regard passe au large
                    float3 q = new float3(h.ou.x, sol(h.ou.x, h.ou.y) + h.hauteur + POITRINE, h.ou.y) - oeil; float t = math.dot(q, sens), ecart = math.length(q - t * sens), large = FROLE + DE_LOIN * t; if (t <= 0 || t > jusque || ecart > large) continue; float note = ecart < TOUCHE ? t : 1e4f * ecart / large; if (note < mieux) { mieux = note; trouve = k; }
                }
            }
            return trouve;
        }

        // Pose les pieds d'un homme sur ce qui le porte.
        static void Asseoir(ref Homme h, in PlaceFoulee f, in Relief relief)
        {
            if (!f.presente) { h.hauteur = 0; return; }
            if (h.niveau == Niveau.Rampe) { float3 q = f.rampes[h.appui].Ou(h.avancee); h.ou = q.xz; h.hauteur = q.y - relief.Lire(h.ou).x; }
            else if (h.niveau == Niveau.Ronde) { var r = f.rondes[h.appui]; h.hauteur = f.Chemin(r, r.Vers(h.ou).x) - relief.Lire(h.ou).x; }
            else h.hauteur = f.Lever(h.ou, relief);
        }

        partial struct Mouvoir
        {
            // Où il va tout de suite : au bout de la rue, au pied d'un escalier. `reste` : ce qu'il lui reste à faire ; `rampe` : celle qu'il prend, le bout par où il y entre et son sens.
            struct Allure { public float2 vise, avec, sensDeLaRue; public float reste, bout, limite, cap; public int rampe; public sbyte sens; public bool echelle; }

            // Vers où il s'enfuit : dans les rues, d'où il vient ; dehors, là d'où son armée est venue.
            But Fuir(in Homme h, in TroupeEnMarche t)
            {
                if (t.dedans && t.bornes > 1) { float2 la = CheminDeTroupe.Vers(chemins, t.chemin, t.bornes, h.ou); float s = math.max(0.5f, la.y - 6); float2 ou = CheminDeTroupe.Placer(chemins, t.chemin, t.bornes, s, la.x, out float2 sens); return new But { ou = ou, cap = Cap(-sens), s = s, cote = la.x, dedans = true }; }
                float de = (Tirage(h.hasard, 7) - 0.5f) * 0.9f; math.sincos(de, out float sin, out float cos); return new But { ou = h.ou + 30 * new float2(t.arriere.x * cos - t.arriere.y * sin, t.arriere.x * sin + t.arriere.y * cos), cap = Cap(t.arriere), dedans = t.dedans };
            }

            Allure Aller(in Homme h, in TroupeEnMarche t, in But but)
            {
                var a = new Allure { vise = but.ou, rampe = -1, avec = h.etat == EtatDHomme.Fuyard || t.disposition != Disposition.Bloc ? 0 : t.elan }; if (!place.presente) return a;
                if (h.niveau == Niveau.Rampe) { DeRampe(ref a, h, but); return a; }
                if (h.niveau == Niveau.Ronde)
                {
                    if (but.niveau == Niveau.Ronde && but.appui == h.appui) return a; var r = place.rondes[h.appui]; int k = -1;
                    if (but.niveau == Niveau.Ronde) { int d = place.Tour(h.appui, but.appui); k = d > 0 ? r.suivant : r.avant; if (math.abs(d) > 5 || k >= 0 && r.perce && (r.Vers(h.ou).x < r.milieu) == d > 0) k = -1; }
                    if (k < 0) k = Sortie(r, h.appui, h.ou, but.dedans); if (k < 0) { a.vise = h.ou; return a; } Prendre(ref a, k, place.rampes[k].genre != GenreDeRampe.Passage || place.rampes[k].ronde != h.appui, h.ou); return a;
                }
                // À terre. On monte à un mur par l'escalier qui mène le plus près de sa place ; on entre par une échelle quand la troupe est entrée par là.
                int monte = -1; if (but.niveau == Niveau.Ronde) monte = Escalier(place.rondes[but.appui], but.ou, h.ou); else if (but.niveau == Niveau.Rampe) monte = but.appui; else if (but.dedans && t.franchi >= 0 && Dehors(place.rondes[t.franchi], h.ou)) monte = Echelle(t, h.ou);
                bool suit = t.bornes > 1 && h.etat != EtatDHomme.Fuyard; if (monte >= 0 && place.rampes[monte].levee < 1) { var e = place.rampes[monte]; a.vise = e.pied + math.normalizesafe(e.pied - e.haut) * DEVANT_L_ECHELLE; return a; } // on la dresse encore
                if (monte >= 0)
                {
                    float2 pied = place.rampes[monte].pied; if (!suit || t.disposition == Disposition.Echelles || math.distance(pied, h.ou) < 9 || place.rampes[monte].genre == GenreDeRampe.Echelle) { Prendre(ref a, monte, false, h.ou); return a; }
                    // L'escalier est loin : on le rejoint par les rues.
                    float2 moi = CheminDeTroupe.Vers(chemins, t.chemin, t.bornes, h.ou); float but_ = CheminDeTroupe.Vers(chemins, t.chemin, t.bornes, pied).y; if (math.abs(but_ - moi.y) < 3) { Prendre(ref a, monte, false, h.ou); return a; } Longer(ref a, t, moi, but_, 0); return a;
                }
                if (suit && but.dedans && (t.disposition == Disposition.File || t.disposition == Disposition.Echelles)) Longer(ref a, t, CheminDeTroupe.Vers(chemins, t.chemin, t.bornes, h.ou), but.s, but.cote);
                // Loin de la brèche qu'il va garder, il la rejoint par les rues.
                else if (suit && but.dedans && t.disposition == Disposition.Passage && math.distance(but.ou, h.ou) > PAR_LES_RUES) { float2 moi = CheminDeTroupe.Vers(chemins, t.chemin, t.bornes, h.ou); float la = CheminDeTroupe.Vers(chemins, t.chemin, t.bornes, but.ou).y; if (math.abs(la - moi.y) > 3) Longer(ref a, t, moi, la, math.clamp(moi.x, -2, 2)); }
                return a;
            }
            const float PAR_LES_RUES = 9;

            // Le long de la rue, un bout après l'autre : on ne coupe pas par les maisons.
            void Longer(ref Allure a, in TroupeEnMarche t, float2 moi, float s, float cote)
            {
                const float PAS = 3.2f; float reste = s - moi.y; a.reste = math.abs(reste); CheminDeTroupe.Placer(chemins, t.chemin, t.bornes, moi.y, 0, out a.sensDeLaRue); if (math.abs(reste) > PAS) { s = moi.y + math.sign(reste) * PAS; if (math.abs(moi.x) > 9) cote = 0; }
                a.vise = CheminDeTroupe.Placer(chemins, t.chemin, t.bornes, s, cote, out _); a.avec = a.sensDeLaRue * t.allure;
            }

            void Prendre(ref Allure a, int k, bool parLeHaut, float2 ici) { var e = place.rampes[k]; a.rampe = k; a.echelle = e.genre == GenreDeRampe.Echelle; a.bout = parLeHaut ? 1 : 0; a.sens = (sbyte)(parLeHaut ? -1 : 1); a.vise = parLeHaut ? e.haut : e.pied; a.avec = 0; a.reste = math.distance(a.vise, ici) + 3; }

            void DeRampe(ref Allure a, in Homme h, in But but)
            {
                var e = place.rampes[h.appui]; a.rampe = h.appui; a.echelle = e.genre == GenreDeRampe.Echelle; a.avec = 0; bool ici = but.niveau == Niveau.Rampe && but.appui == h.appui, monte;
                if (e.genre == GenreDeRampe.Passage) monte = but.niveau == Niveau.Ronde ? but.appui == e.autre || but.appui != e.ronde && place.Tour(e.ronde, but.appui) > 0 : h.sens > 0;
                else if (ici) monte = but.avancee >= h.avancee; else if (but.niveau == Niveau.Ronde) monte = true; else monte = a.echelle && but.dedans;
                a.sens = (sbyte)(monte ? 1 : -1); a.limite = ici ? but.avancee : monte ? 1 : 0; a.reste = 2; float2 long_ = e.haut - e.pied; a.cap = Cap(a.echelle || monte ? long_ : -long_);
            }

            // Par où quitter ce mur : l'escalier le plus proche, ou une échelle dressée pour qui repart dehors.
            int Sortie(in Ronde r, int pan, float2 ici, bool dedans)
            {
                int mieux = -1; float pres = 1e6f; bool gauche = r.Vers(ici).x < r.milieu;
                if (!dedans) for (int k = 0; k < place.nombreDeRampes; k++) { var e = place.rampes[k]; if (e.genre != GenreDeRampe.Echelle || e.ronde != pan || e.levee < 1 || r.perce && r.Vers(e.haut).x < r.milieu != gauche) continue; float d = math.distance(e.haut, ici); if (d < pres) { pres = d; mieux = k; } }
                if (mieux < 0) for (int k = r.escalier; k < r.escalier + r.escaliers; k++) { var e = place.rampes[k]; if (r.perce && r.Vers(e.haut).x < r.milieu != gauche) continue; float d = math.distance(e.haut, ici); if (d < pres) { pres = d; mieux = k; } } return mieux;
            }
            int Escalier(in Ronde r, float2 place_, float2 ici) { int mieux = -1; float pres = 1e6f; for (int k = r.escalier; k < r.escalier + r.escaliers; k++) { var e = place.rampes[k]; if (r.perce && r.Vers(e.haut).x < r.milieu != r.Vers(place_).x < r.milieu) continue; float d = math.distance(e.haut, place_) + 0.35f * math.distance(e.pied, ici); if (d < pres) { pres = d; mieux = k; } } return mieux; }
            int Echelle(in TroupeEnMarche t, float2 ici) { int mieux = -1; float pres = 1e6f; for (int k = t.premiere; k < t.premiere + t.dressees; k++) { float d = math.distance(place.rampes[k].pied, ici); if (d < pres) { pres = d; mieux = k; } } return mieux; }
            static bool Dehors(in Ronde r, float2 p) { float2 q = r.Vers(p); return q.y < 0.3f && q.y > -45 && q.x > r.debut - 25 && q.x < r.fin + 25; }

            // Un pas de plus sur sa rampe ; rend la vitesse qu'il y a. `libre` : jusqu'à celui de devant.
            float Gravir(ref Homme h, in Allure a, float libre, bool fuit)
            {
                var e = place.rampes[h.appui]; float longueur = e.Longueur, vite = (a.echelle ? 0.78f : e.genre == GenreDeRampe.Passage ? 1.7f : 1.25f) * (fuit ? 1.35f : 1) * (0.9f + 0.2f * Tirage(h.hasard, 3)), reste = (a.limite - h.avancee) * a.sens * longueur, pas = math.max(0, math.min(vite * dt, math.min(reste, libre - (a.echelle ? 1.3f : 0.75f))));
                h.sens = a.sens; h.avancee += a.sens * pas / longueur; float3 q = e.Ou(h.avancee); float2 vers = q.xz - h.ou; float d = math.length(vers), au = 2.4f * dt; float2 la = d > au ? h.ou + vers * (au / d) : q.xz; h.elan = (la - h.ou) / dt; h.ou = la; h.hauteur = q.y - relief.Lire(h.ou).x;
                if (reste - pas < 0.02f && (a.limite == 0 || a.limite == 1) && d < 0.5f)
                {
                    if (e.genre == GenreDeRampe.Passage) { h.niveau = Niveau.Ronde; h.appui = (short)(a.sens > 0 ? e.autre : e.ronde); } else if (a.sens > 0) { h.niveau = Niveau.Ronde; h.appui = (short)e.ronde; } else { h.niveau = Niveau.Sol; h.appui = 0; h.hauteur = place.Lever(h.ou, relief); } h.sens = 0;
                }
                return pas / dt;
            }

            // De combien il penche, par mètre de haut : une échelle est couchée contre son mur, et qui la monte l'est avec elle.
            float2 Pencher(in Homme h) { if (h.niveau != Niveau.Rampe || h.appui < 0) return 0; var e = place.rampes[h.appui]; return e.genre == GenreDeRampe.Echelle && h.avancee > 0.02f && h.avancee < Rampe.CRENEAU ? e.Penche : 0; }

            // Ce qui le retient, une fois son pas fait : le bord d'un chemin de ronde, le mur d'une maison ; et la rampe qu'il attendait, si elle est libre.
            void Fouler(ref Homme h, in Allure a, float libre)
            {
                if (h.niveau == Niveau.Ronde)
                {
                    var r = place.rondes[h.appui]; float2 q = r.Vers(h.ou), avant_ = r.Vers(h.ou - h.elan * dt); float tient = Garder(r, q.x), glisse = EN_COURANT * 1.3f * dt; q.x = r.perce ? q.x + math.clamp(tient - q.x, -glisse, glisse) : tient; q.y = math.clamp(q.y, math.min(Ronde.PARAPET, avant_.y), math.max(Ronde.BORD, avant_.y)); h.ou = r.Ou(q.x, q.y); h.hauteur = place.Chemin(r, q.x) - relief.Lire(h.ou).x;
                }
                else
                {
                    float loin = place.Loin(h.ou, out float2 dehors); if (loin < CORPS) { h.ou += dehors * math.min(CORPS - loin, 3 * dt); float dans = math.dot(h.elan, dehors); if (dans < 0) h.elan -= dehors * dans; } float leve = place.Lever(h.ou, relief); h.hauteur = math.lerp(h.hauteur, leve, 1 - math.exp(-dt * 9));
                }
                if (a.rampe >= 0 && libre > 0 && math.distance(h.ou, a.vise) < (h.niveau == Niveau.Ronde ? D_EN_HAUT : AU_PIED)) { h.niveau = Niveau.Rampe; h.appui = (short)a.rampe; h.avancee = a.bout; h.sens = a.sens; }
            }

            // Un chemin de ronde n'a pas la largeur d'un homme couché : qui y tombe tourne, et s'y couche en long.
            void Coucher(ref Homme h, in Ronde r, ref float2 q)
            {
                const float TOURNE = 5, GLISSE = 1; q.x = math.clamp(q.x, r.debut, r.fin); q.y += math.clamp(math.clamp(q.y, COUCHE_DE, COUCHE_A) - q.y, -GLISSE * dt, GLISSE * dt); float long_ = Cap(r.sens), reste = Ecart(h.cap, long_); if (math.abs(reste) > math.PI / 2) reste = Ecart(h.cap, long_ + math.PI); h.cap += math.clamp(reste, -TOURNE * dt, TOURNE * dt);
            }

            // Un homme touché sur une échelle en tombe ; un mur qui s'effondre emporte ses morts.
            void Choir(ref Homme h)
            {
                if (h.niveau == Niveau.Ronde) { var r = place.rondes[h.appui]; float2 q = r.Vers(h.ou); if (!r.perce || math.abs(q.x - r.milieu) > r.breche) { Coucher(ref h, r, ref q); h.ou = r.Ou(q.x, q.y); h.hauteur = place.Chemin(r, q.x) - relief.Lire(h.ou).x; return; } h.niveau = Niveau.Rampe; h.appui = -1; h.depuis = 0; }
                float bas = place.Lever(h.ou, relief); if (h.niveau == Niveau.Sol) { h.hauteur = bas; return; }
                if (h.appui >= 0) { var e = place.rampes[h.appui]; h.ou += math.normalizesafe(e.genre == GenreDeRampe.Echelle ? e.pied - e.haut : new float2(-(e.haut - e.pied).y, (e.haut - e.pied).x)) * 1.3f * dt; } h.hauteur -= 9.8f * h.depuis * dt; if (h.hauteur <= bas) { h.hauteur = bas; h.niveau = Niveau.Sol; }
            }
        }
    }
}
