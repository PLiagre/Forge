using System;
using System.Collections;
using System.Linq;
using Forge.Bataille;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;
using static ForgeLocal3D.Captures.EpreuveDeBataille;

namespace ForgeLocal3D.Captures
{
    // Un siège mené à la souris contre le vrai service, qui doit porter son drapeau d'épreuve (`-forgeServiceEpreuve`) : lui seul pose un siège vieux de tant de jours. Quatre groupes, chacun sur un
    // monde neuf. Dans les deux premiers, le joueur défend sa capitale contre le même ennemi, avec la même garnison et les mêmes ordres : seul le mur diffère, et il décide de la ville.
    //   siege         1-ville       le joueur entre dans sa ville : ses portes sont closes, son guet est sur les murs, et un clic sur l'alerte du siège mène au camp de l'ennemi, la ville derrière ;
    //                 2-rencontre   de retour sur la carte, le temps lancé s'arrête devant l'assaut ;
    //                 3-murs        « Mener la bataille » ouvre la ville, la garnison sur ses murs ; joué sans la carte, il s'ouvre comme `--siege` ;
    //                 4-ordres      des arbalétriers garnissent un mur, une troupe tient la porte, une autre attend derrière le mur battu : le monde a inscrit ces ordres-là ;
    //                 5-breche      ce mur tombe sous les machines ;
    //                 6-tenir       la réserve tient la brèche, et le capitaine reprend la main ;
    //                 7-fin         la ville tient ;
    //                 8-carte       la carte dit les pertes, et ce que la place a souffert ;
    //                 9-lendemain   dans la ville, la brèche est là où la bataille l'a ouverte et où `/cite` la dit.
    //   siege-breche  1-murs        quatre jours plus tard, le mur est déjà par terre quand l'assaut commence ;
    //                 2-rue         l'ennemi est entré, on se bat entre les maisons ;
    //                 3-fin         la ville tombe ;
    //                 4-carte, 5-lendemain   comme pour l'autre : la ville a changé de maître et garde sa brèche.
    //   siege-leve    1-repousse    le capitaine du joueur a tenu la ville ; le jour même, l'ennemi campe encore devant ;
    //                 2-leve        l'IA rappelle cette armée : son camp s'en va, les bois y reviennent, les portes se rouvrent ;
    //                 3-reparer     le joueur fait réparer le mur, qui se remonte derrière son échafaudage ;
    //                 4-releve      il est entier.
    //                 Ce groupe veut aussi l'IA (`-forgeServiceIa`) : seule elle commande l'armée d'un autre.
    //   siege-assaut  1-ordre       le joueur campe devant la ville d'un autre, que le jeu ne dessine pas : sa fiche d'armée porte l'ordre d'assaut ;
    //                 2-devant      le lendemain, « Mener la bataille » ouvre cette ville, composée de ce que le monde en sert ;
    //                 3-ordres      une troupe prendra un mur aux échelles, une autre la porte au bélier, une autre entrera par la brèche ;
    //                 4-echelles    ses hommes montent ;
    //                 5-breche      on se bat dans la brèche ;
    //                 6-fin         la ville est prise ;
    //                 7-carte       elle est à lui.
    // Tous partent du premier jour du monde, sous la neige : la boue d'un autre jour ralentit l'assaut, et la même ville pourrait tenir deux fois.
    // La carte et la ville lisent le port du jeu ; le champ s'ouvre sur n'importe lequel.
    static class ScenarioSiege
    {
        const int ASSAILLANTS = 2450, GARNISON = 2300, A_SON_TOUR = 3200, SON_MUR_TIENT = 16, UN_MUR_DE_MOINS = 20; const long CHAMBERY = 10433; const float AU_MEME_ENDROIT = 1, A_LA_BRECHE = 300;
        static int battu = -1, garde = -1, reserve = -1; static float2 breche; static long brulees;
        static EssaiDeBataille Essai(int jours) => new EssaiDeBataille { Hommes = ASSAILLANTS, Jours = jours, Role = CampDeBataille.DEFENSEUR, Garnison = GARNISON };
        static MainSurLaPlace Murs => champ.Main.Murs; static OuvrageVise Battu => OuvrageVise.Pan(battu);
        static float Reste => MainSurLaPlace.Reste(champ.Armees.Film.Pas(champ.Armees.Film.Intervalle).Place, Battu);
        static CiteLue Servie(long cellule = CHAMBERY) => Demander(() => { using (var c = new ClientCite(Port, DELAI)) return c.Lire(cellule); });

        // ---------- Un mur qui tient encore ----------

        [ScenarioDeCapture("siege", "1-ville", Largeur = LARGE, Hauteur = HAUT, Ticks = PREMIER_JOUR)]
        static IEnumerator Ville(Camera camera)
        {
            for (var e = PrendreLaSavoie(); e.MoveNext();) yield return null; Demander(() => { using (var c = new ClientBataille(Port, DELAI)) return c.MonterUnSiege(ASSAILLANTS, SON_MUR_TIENT, CampDeBataille.DEFENSEUR, null, GARNISON); }); CiteDeMontagne cite = null; for (var e = Entrer(x => cite = x); e.MoveNext();) yield return null;
            var s = Servie().Siege ?? throw Faux("le monde ne dit personne devant la ville"); if (cite.Siege == null || cite.Siege.Machines != s.Machines || cite.Guet == null || cite.Guet.Nombre < 40) throw Faux("devant la ville : " + cite.Siege?.Machines + " machines pour " + s.Machines + ", " + cite.Guet?.Nombre + " guetteurs");
            for (int k = 0; k < cite.NombreDePortes; k++) if (cite.PorteDeVille(k) is PorteDeMur q && q.ouvrage == ClientCite.ENCEINTE && q.Etat != EtatDePorte.Close) throw Faux("la porte « " + q.nom + " » est ouverte devant l'ennemi");
            Debug.Log("CAPTURE siege : " + s.Hommes + " hommes et " + s.Machines + " machines devant la ville depuis " + s.Jours + " jours, " + s.Garnison + " la gardent, " + cite.Guet.Nombre + " au guet"); for (var e = SuivreLAlerte(cite); e.MoveNext();) yield return null; float2 camp = cite.Siege.Plan.Camp, mur = cite.PanDeVille(s.Camp).Milieu; if (!Voit(cite, camp) || !Voit(cite, mur)) throw Faux("l'alerte du siège ne montre pas à la fois le camp, en " + camp + ", et le mur qu'il bat, en " + mur); yield return Decor(cite).vue;
        }

        [ScenarioDeCapture("siege", "2-rencontre", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Rencontre(Camera camera)
        {
            var poste_ = ScenarioChambery.Cite().GetComponent<PosteDeLaCite>(); GestesDeCapture.CliquerAuPointeur(poste_.Toile.worldCamera, ScenarioChambery.Bouton(poste_, BarreDeLaCite.CARTE)); for (var e = ALaCarte(); e.MoveNext();) yield return null; EngagementLu b = null; for (var e = Rencontrer(x => b = x); e.MoveNext();) yield return null;
            if (b.CellId != CHAMBERY || b.Assaut == null || b.CampDe(EssaiDeBataille.MAISON)?.Assaillant != false || b.Assaut.Breches != 0) throw Faux("ce n'est pas l'assaut attendu : en " + b.CellId + ", " + b.Assaut?.Breches + " brèches"); var (carte, cabinet, _) = ScenarioAccueil.Lire(); Offre(cabinet, FenetreDeBataille.MENER, FenetreDeBataille.CONFIER); yield return carte.camera;
        }

        [ScenarioDeCapture("siege", "3-murs", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator SurLesMurs(Camera camera)
        {
            for (var e = Mener(Essai(SON_MUR_TIENT)); e.MoveNext();) yield return null; Situer(); if (Reste <= 0 || Reste > 0.05f) throw Faux("il reste " + Reste + " du mur battu : l'épreuve attend qu'il tombe pendant l'assaut"); for (var e = Poser(1.5f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege", "4-ordres", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Ordres(Camera camera)
        {
            for (var e = Disposer(); e.MoveNext();) yield return null; for (var e = Poser(0.6f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege", "5-breche", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Breche(Camera camera)
        {
            for (var e = Defendre(); e.MoveNext();) yield return null; for (var e = Presto(() => Reste <= 0, "le mur battu ne tombe pas"); e.MoveNext();) yield return null; Debug.Log("CAPTURE siege : le mur " + battu + " tombe à " + champ.Armees.Film.Temps + " s"); champ.Oeil.Montrer(breche, 60, true); for (var e = Poser(0.3f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege", "6-tenir", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Tenir(Camera camera)
        {
            for (var e = TenirLaBreche(); e.MoveNext();) yield return null; for (var e = Presto(() => champ.Armees.Scene.Vues[reserve].attitude == Attitude.Melee || champ.Armees.Film.Temps > 420, "le combat s'arrête"); e.MoveNext();) yield return null;
            champ.Main.Lacher(); champ.Oeil.Montrer(breche, 45, true); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege", "7-fin", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Tenue(Camera camera) { for (var e = Conclure(tenue: true); e.MoveNext();) yield return null; yield return vitre; }

        [ScenarioDeCapture("siege", "8-carte", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Bilan(Camera camera) { for (var e = LireLeBilan(tenue: true); e.MoveNext();) yield return null; yield return ScenarioAccueil.Lire().Item1.camera; }

        [ScenarioDeCapture("siege", "9-lendemain", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Lendemain(Camera camera) { CiteDeMontagne cite = null; for (var e = Retrouver(tenue: true, x => cite = x); e.MoveNext();) yield return null; yield return Decor(cite).vue; }

        // ---------- Un mur de moins ----------

        [ScenarioDeCapture("siege-breche", "1-murs", Largeur = LARGE, Hauteur = HAUT, Ticks = PREMIER_JOUR)]
        static IEnumerator MursPerces(Camera camera)
        {
            for (var e = Mener(Essai(UN_MUR_DE_MOINS)); e.MoveNext();) yield return null; Situer(); var dit = Servie().Degats.Where(d => d.Genre == ClientCite.PAN && d.Reste <= 0).ToArray(); if (Reste > 0 || dit.Length != 1 || dit[0].Rang != battu || Loin(dit[0], breche) > AU_MEME_ENDROIT || champ.Terrain.Pan(battu)?.Perce != true) throw Faux("la bataille ne s'ouvre pas sur la brèche que le monde dit");
            for (var e = Disposer(); e.MoveNext();) yield return null; for (var e = Poser(0.6f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege-breche", "2-rue", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Rue(Camera camera)
        {
            for (var e = Defendre(); e.MoveNext();) yield return null; for (var e = Presto(() => champ.Armees.Film.Temps >= A_LA_BRECHE, "le combat s'arrête"); e.MoveNext();) yield return null; for (var e = TenirLaBreche(); e.MoveNext();) yield return null;
            var cite = ScenarioChambery.Cite(); var facades = cite.Maisons.Keys.Select(r => (cite.Site.Lots[r].A + cite.Site.Lots[r].B) / 2).ToArray(); bool DansUneRue(float2 p) => facades.Count(f => math.distance(f, p) < 25) >= 8;
            var vues = champ.Armees.Scene.Vues; bool Entree(int i) => !champ.Main.ALui(i) && vues[i].lieu == LieuDeTroupe.Dedans && vues[i].attitude == Attitude.Melee; for (var e = Presto(() => Enumerable.Range(0, vues.Count).Any(i => Entree(i) && DansUneRue(vues[i].centre)), "l'ennemi ne se bat dans aucune rue"); e.MoveNext();) yield return null;
            for (var e = Jouer(15); e.MoveNext();) yield return null; champ.Main.Lacher(); var h = champ.Armees.Hommes; for (var e = MontrerLaFoule(Enumerable.Range(0, vues.Count).Where(Entree).SelectMany(i => Enumerable.Range(0, h.Debout(i)).Select(p => (float2)h.Tous[h.Homme(i, p)].ou)).Where(DansUneRue).ToArray()); e.MoveNext();) yield return null; for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }
        // Là où ces hommes sont le plus serrés, du côté d'où les maisons en cachent le moins.
        static IEnumerator MontrerLaFoule(float2[] hommes)
        {
            const float DE_PRES = 45, AUTOUR = 12; const int ASSEZ = 60; if (hommes.Length < ASSEZ) throw Faux(hommes.Length + " ennemis dans les rues : l'épreuve en attend au moins " + ASSEZ); float2 la = hommes.Where((_, k) => k % 6 == 0).OrderByDescending(p => hommes.Count(q => math.distance(p, q) < AUTOUR)).First(); var foule = hommes.Where(q => math.distance(la, q) < 2 * AUTOUR).ToArray();
            int EnVue() => foule.Count(p => { var e = Sol(p); return e.x > 0 && e.y > 0 && e.x < LARGE && e.y < HAUT && champ.Oeil.SousLaSouris(e, out var vu) && math.distance(new float2(vu.x, vu.z), p) < 2; });
            int vus = 0; float cap = 0; for (int k = 0; k < 8; k++) { champ.Oeil.Aller(la, k * 45, DE_PRES, true); yield return null; yield return null; int n = EnVue(); if (n > vus) (vus, cap) = (n, k * 45); } if (vus < ASSEZ) throw Faux("on ne voit que " + vus + " ennemis sur " + foule.Length + " dans la rue la plus pleine, en " + la);
            champ.Oeil.Aller(la, cap, DE_PRES, true); Debug.Log("CAPTURE siege : on se bat dans la ville à " + champ.Armees.Film.Temps + " s, en " + la + " : " + vus + " ennemis en vue");
        }

        [ScenarioDeCapture("siege-breche", "3-fin", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Perdue(Camera camera) { for (var e = Conclure(tenue: false); e.MoveNext();) yield return null; yield return vitre; }

        [ScenarioDeCapture("siege-breche", "4-carte", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator BilanDeLaPerte(Camera camera) { for (var e = LireLeBilan(tenue: false); e.MoveNext();) yield return null; yield return ScenarioAccueil.Lire().Item1.camera; }

        [ScenarioDeCapture("siege-breche", "5-lendemain", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator LendemainDeLaPerte(Camera camera) { CiteDeMontagne cite = null; for (var e = Retrouver(tenue: false, x => cite = x); e.MoveNext();) yield return null; yield return Decor(cite).vue; }

        // ---------- L'ennemi s'en va ----------

        [ScenarioDeCapture("siege-leve", "1-repousse", Largeur = LARGE, Hauteur = HAUT, Ticks = PREMIER_JOUR)]
        static IEnumerator Repousse(Camera camera)
        {
            for (var e = PrendreLaSavoie(); e.MoveNext();) yield return null; Demander(() => { using (var c = new ClientBataille(Port, DELAI)) return c.MonterUnSiege(ASSAILLANTS, SON_MUR_TIENT, CampDeBataille.DEFENSEUR, null, GARNISON); }); EngagementLu b = null; for (var e = Rencontrer(x => b = x); e.MoveNext();) yield return null;
            var (_, cabinet, _) = ScenarioAccueil.Lire(); GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, Commande(cabinet, FenetreDeBataille.CONFIER) ?? throw Faux("« " + FenetreDeBataille.CONFIER + " » ne se presse pas")); for (var e = AttentesDeCapture.Jusqua(() => cabinet.Ecran.Etat.Bataille(b.Identifiant)?.Etat == EngagementLu.FINIE, () => "le capitaine ne livre pas la bataille"); e.MoveNext();) yield return null; if (Engagee(b.Identifiant).PlacePrise) throw Faux("la ville devait tenir");
            CiteDeMontagne cite = null; for (var e = Entrer(x => cite = x); e.MoveNext();) yield return null; var tombes = Servie().Degats.Where(d => d.Genre == ClientCite.PAN && d.Reste <= 0).ToArray(); if (tombes.Length != 1 || !cite.PanDeVille(tombes[0].Rang).Perce) throw Faux(tombes.Length + " murs par terre au monde, un seul attendu, et percé dans la ville"); battu = tombes[0].Rang; breche = cite.PanDeVille(battu).Milieu;
            if (cite.Siege == null) throw Faux("l'ennemi est parti le jour même de l'assaut"); for (var e = SuivreLAlerte(cite); e.MoveNext();) yield return null; yield return Decor(cite).vue;
        }

        // Rien ne bouge sauf ce que l'ennemi avait mis là : la photo se compare à celle d'avant.
        [ScenarioDeCapture("siege-leve", "2-leve", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Leve(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var decor = Decor(cite); var plan = cite.Siege.Plan; int Tentes() => decor.Objets.Count(b => b.objet != null && b.objet.name.StartsWith("Tentes ", StringComparison.Ordinal)); int Abattus() => decor.Foret.Abattus(plan.Bas, plan.Haut).Count; int tentes = Tentes(), abattus = Abattus(); if (tentes == 0 || abattus == 0) throw Faux("échantillon vide : " + tentes + " carreaux de tentes et " + abattus + " arbres abattus avant le départ");
            for (int j = 0; j < 3 && Servie().Siege != null; j++) for (var e = ScenarioBatirChambery.Jouer(Port, 1); e.MoveNext();) yield return null; if (Servie().Siege != null) throw Faux("l'ennemi repoussé reste devant la ville : l'IA ne joue pas, ou n'a rien à en faire"); for (var e = ScenarioBatirChambery.Suivre(cite); e.MoveNext();) yield return null;
            if (cite.Siege != null || cite.Guet != null || Tentes() > 0) throw Faux("l'ennemi est parti, et il reste " + Tentes() + " carreaux de tentes, " + (cite.Siege?.Machines ?? 0) + " machines et " + (cite.Guet?.Nombre ?? 0) + " guetteurs"); if (Abattus() >= abattus) throw Faux("les bois ne reviennent pas où il campait : " + Abattus() + " arbres abattus, " + abattus + " avant son départ");
            for (int k = 0; k < cite.NombreDePortes; k++) if (cite.PorteDeVille(k) is PorteDeMur q && q.ouvrage == ClientCite.ENCEINTE && q.Etat == EtatDePorte.Close) throw Faux("la porte « " + q.nom + " » reste close après le départ de l'ennemi"); if (!cite.PanDeVille(battu).Perce) throw Faux("la brèche s'est refermée seule");
            Debug.Log("CAPTURE siege : le camp est levé, " + tentes + " carreaux de tentes ont disparu et " + (abattus - Abattus()) + " arbres sont revenus"); for (var e = Presenter(cite); e.MoveNext();) yield return null; yield return decor.vue;
        }

        // Le mur abîmé de la page des travaux mène à sa réparation ; l'ordre se presse, et le chantier se voit quand il est à moitié fait.
        [ScenarioDeCapture("siege-leve", "3-reparer", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Reparer(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var poste_ = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(Decor(cite)); for (var e = ScenarioBatirChambery.Ouvrir(poste_, PagesDeLaVille.TRAVAUX); e.MoveNext();) yield return null; for (var e = ScenarioBatirChambery.Presser(poste_, MotsDesTravaux.DesDegats(cite.Etat, cite.Site)[0].Libelle, poste_.Volet.Cadre); e.MoveNext();) yield return null;
            if (poste_.Etat.Cible?.ouvrage != ClientCite.REPARATION) throw Faux("le mur abîmé mène à « " + poste_.Etat.Cible + " »"); for (var e = ScenarioBatirChambery.Commander(cite, poste_, MotsDesTravaux.REPARER); e.MoveNext();) yield return null; for (int j = 0; j < 20 && !(cite.Chantiers.FirstOrDefault()?.Part > 0.45); j++) for (var e = Avancer(cite); e.MoveNext();) yield return null;
            var o = cite.Chantiers.FirstOrDefault(); if (o == null || o.Ouvrage != ClientCite.REPARATION || !cite.PanDeVille(battu).Perce) throw Faux("aucun chantier ne relève le mur"); Debug.Log("CAPTURE siege : le mur se relève, " + o.Part.ToString("P0") + " faits au jour " + cite.Etat.Tick); for (var e = Contempler(cite); e.MoveNext();) yield return null; yield return Decor(cite).vue;
        }

        [ScenarioDeCapture("siege-leve", "4-releve", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Releve(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); for (int j = 0; j < 30 && cite.Chantiers.Any(); j++) for (var e = Avancer(cite); e.MoveNext();) yield return null; if (cite.Chantiers.Any() || cite.PanDeVille(battu).Perce || Servie().Degats.Any(d => d.Genre == ClientCite.PAN && d.Rang == battu)) throw Faux("le mur n'est pas relevé");
            Debug.Log("CAPTURE siege : le mur est relevé au jour " + cite.Etat.Tick); for (var e = Contempler(cite); e.MoveNext();) yield return null; yield return Decor(cite).vue;
        }
        // Un jour passe, et la ville le montre.
        static IEnumerator Avancer(CiteDeMontagne cite) { for (var e = ScenarioBatirChambery.Jouer(Port, 1); e.MoveNext();) yield return null; for (var e = ScenarioBatirChambery.Suivre(cite); e.MoveNext();) yield return null; }

        // ---------- La ville d'un autre ----------

        static int echelles = -1, belier = -1, percee = -1;

        [ScenarioDeCapture("siege-assaut", "1-ordre", Largeur = LARGE, Hauteur = HAUT, Ticks = PREMIER_JOUR)]
        static IEnumerator Ordre(Camera camera)
        {
            // Le siège se pose devant une carte déjà lue : elle le voit au jour suivant.
            for (var e = PrendreLaSavoie(); e.MoveNext();) yield return null; var siege = Demander(() => { using (var c = new ClientBataille(Port, DELAI)) return c.MonterUnSiege(A_SON_TOUR, UN_MUR_DE_MOINS - 1, CampDeBataille.ASSAILLANT); }); Demander(() => { using (var h = new ClientHorloge(Port, DELAI)) return h.Jouer(1); });
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); OrdresDUneArmee Armee() => cabinet.Ecran.Etat.Ordres?.Armees.SingleOrDefault(a => a.Identifiant == siege.Armee); for (var e = AttentesDeCapture.Jusqua(() => Armee()?.Assaut != null && guerre.Guerres != null && guerre.Guerres.Armees.Any(a => a.Identifiant == siege.Armee), () => "la carte ne voit pas l'armée devant la place"); e.MoveNext();) yield return null;
            var p = carte.PositionSurLaCarte(guerre.Guerres.Armees.Single(a => a.Identifiant == siege.Armee).Point, 0) ?? throw Faux("l'armée est hors de la carte"); ScenarioAccueil.Viser(carte, guerre, new Vector2(p.x, p.z), DEMI_KM); cabinet.Armee.Choisir(siege.Armee); Button Donner() => cabinet.Armee.Cadre.GetComponentsInChildren<Button>().SingleOrDefault(b => b.name == FicheDArmee.DONNER_L_ASSAUT && b.interactable);
            for (var e = AttentesDeCapture.Jusqua(() => Donner() != null, () => "la fiche n'offre pas l'assaut"); e.MoveNext();) yield return null; GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, Donner()); for (var e = AttentesDeCapture.Jusqua(() => Armee()?.Ordre?.Type == OrdreDuJour.DONNER_L_ASSAUT, () => "le monde n'a pas reçu l'ordre d'assaut"); e.MoveNext();) yield return null;
            for (var e = Attendre(3); e.MoveNext();) yield return null; Lisible(cabinet.Armee.Cadre, "la fiche de l'armée"); yield return carte.camera;
        }

        [ScenarioDeCapture("siege-assaut", "2-devant", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Devant(Camera camera)
        {
            if (Object.FindFirstObjectByType<CabinetDeCarte>() != null) { EngagementLu b = null; for (var e = Rencontrer(x => b = x); e.MoveNext();) yield return null; if (b.Assaut == null || b.CampDe(EssaiDeBataille.MAISON)?.Assaillant != true) throw Faux("ce n'est pas l'assaut du joueur : en " + b.CellId); }
            for (var e = Mener(new EssaiDeBataille { Hommes = A_SON_TOUR, Jours = UN_MUR_DE_MOINS, Role = CampDeBataille.ASSAILLANT }); e.MoveNext();) yield return null; var place = champ.Bataille.Champ.Place; if (Murs == null || !Murs.Assaille || place.Dessinee || !place.Muree) throw Faux("ce n'est pas une ville murée que le jeu ne dessine pas");
            var cite = ((CiteAssaillie)champ.Terrain).Cite; if (Murs.Place.Pans.Any(p => p == null) || Murs.Place.Portes.Any(q => q == null) || cite.Maisons.Count < place.Maisons.Length * 0.9f || cite.Maisons.Count < 100) throw Faux("la ville n'est pas dressée : " + cite.Maisons.Count + " maisons sur " + place.Maisons.Length); Reperer();
            if (Reste > 0 || champ.Terrain.Pan(battu)?.Perce != true) throw Faux("la brèche que le monde dit ne se voit pas"); Debug.Log("CAPTURE siege : " + cite.Maisons.Count + " maisons, " + Murs.Place.Pans.Length + " murs et " + Murs.Place.Portes.Length + " portes dressés, une brèche en " + breche); for (var e = Poser(1.5f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege-assaut", "3-ordres", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator OrdresDAssaut(Camera camera)
        {
            // La porte la plus proche de la brèche, le voisin du mur percé du côté où elle n'est pas, et pour chacun la troupe de pied la plus proche.
            var place = Murs.Place; var vues = champ.Armees.Scene.Vues; int n = place.Pans.Length, porte = Enumerable.Range(0, place.Portes.Length).OrderBy(k => math.distance(place.Portes[k].Milieu, breche)).First(), mur = new[] { (battu + n - 1) % n, (battu + 1) % n }.OrderByDescending(k => math.distance(place.Pans[k].Milieu, place.Portes[porte].Milieu)).First();
            var pietons = Enumerable.Range(0, vues.Count).Where(i => champ.Main.ALui(i) && champ.Bataille.Troupes[i].Arme == ArmeDeTroupe.Pietons).ToList(); int Pres(float2 ou) { int i = pietons.OrderBy(k => math.distance(vues[k].centre, ou)).First(); pietons.Remove(i); return i; } echelles = Pres(place.Pans[mur].Milieu); belier = Pres(place.Portes[porte].Milieu); percee = Pres(breche);
            // Des hommes le garnissent : les montrer, une troupe en main, c'est montrer leur mur.
            for (var e = Prendre(echelles); e.MoveNext();) yield return null; for (var e = Survoler(() => Sur(OuvrageVise.Pan(mur))); e.MoveNext();) yield return null; if (champ.Main.Survolee < 0 || champ.Main.Vise != OuvrageVise.Pan(mur)) throw Faux("la souris sur les défenseurs du mur " + mur + " montre " + (champ.Main.Vise.Rien ? "rien" : ReperesDeLaPlace.Nom(champ.Main.Vise)));
            OrdreInscrit o = null; for (var e = Ordonner(echelles, () => Sur(OuvrageVise.Pan(mur)), x => o = x); e.MoveNext();) yield return null; if (o.Ordre != OrdreDeTroupe.ESCALADER || o.Cible != mur) throw Faux("un clic droit sur le mur " + mur + " ordonne « " + o.Ordre + " » " + o.Cible);
            for (var e = Ordonner(belier, () => Sur(OuvrageVise.Porte(porte)), x => o = x); e.MoveNext();) yield return null; if (o.Ordre != OrdreDeTroupe.ENFONCER || o.Cible != porte) throw Faux("un clic droit sur la porte " + porte + " ordonne « " + o.Ordre + " » " + o.Cible);
            for (var e = Envoyer(percee, () => Sur(Battu), breche, 15, "à la brèche"); e.MoveNext();) yield return null; for (var e = Poser(0.6f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege-assaut", "4-echelles", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Echelles(Camera camera)
        {
            for (var e = Presser(PosteDeLaBataille.ASSAILLIR); e.MoveNext();) yield return null; var vues = champ.Armees.Scene.Vues; for (var e = Presto(() => vues[echelles].echelles > 0 && vues[echelles].attitude == Attitude.Melee, "personne ne monte au mur"); e.MoveNext();) yield return null; for (var e = Jouer(25); e.MoveNext();) yield return null;
            champ.Main.Lacher(); champ.Oeil.Montrer(champ.Armees.Hommes.Milieu(echelles), 45, true); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege-assaut", "5-breche", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator DansLaBreche(Camera camera)
        {
            for (var e = Confier(); e.MoveNext();) yield return null; for (var e = Presto(() => champ.Armees.Scene.Vues[percee].attitude == Attitude.Melee, "personne ne se bat dans la brèche"); e.MoveNext();) yield return null; for (var e = Jouer(15); e.MoveNext();) yield return null; champ.Oeil.Montrer(breche, 45, true); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("siege-assaut", "6-fin", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Prise(Camera camera) { BatailleLue b = null; for (var e = Finir(x => b = x); e.MoveNext();) yield return null; if (b.Issue.Vainqueur != champ.Camp) throw Faux("la ville devait tomber"); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre; }

        [ScenarioDeCapture("siege-assaut", "7-carte", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Conquise(Camera camera)
        {
            EngagementLu b = null; for (var e = RevenirALaCarte(x => b = x); e.MoveNext();) yield return null; string maitre = Demander(() => { using (var c = new ClientGuerre(Port, DELAI)) return c.LireTerres(); }).Terres.Single(t => t.CellId == b.CellId).Maison; if (!b.PlacePrise || maitre != EssaiDeBataille.MAISON) throw Faux("la ville prise est à « " + maitre + " »"); yield return ScenarioAccueil.Lire().Item1.camera;
        }

        // ---------- L'assaut ----------

        // La garnison de Chambéry est celle du joueur.
        static void Situer() { if (Murs == null || Murs.Assaille || champ.Bataille.CellId != CHAMBERY) throw Faux("la garnison de Chambéry n'est pas celle du joueur"); Reperer(); }
        // Le mur le plus abîmé, et son milieu : la brèche s'y ouvrira, ou s'y est ouverte.
        static void Reperer()
        {
            var pire = champ.Armees.Film.Pas(0).Place.Degats.Where(d => d.EstUnPan).OrderBy(d => d.Reste).ToArray(); if (pire.Length == 0) throw Faux("les machines n'ont abîmé aucun mur"); battu = pire[0].Rang; breche = Murs.Place.Pans[battu].Milieu; garde = reserve = -1;
        }

        // Des arbalétriers que personne ne menace viennent sur le voisin du mur battu ; de la réserve, une troupe va tenir la porte la plus proche, l'autre attend derrière ce mur, debout ou non.
        static IEnumerator Disposer()
        {
            var vues = champ.Armees.Scene.Vues; var siennes = Enumerable.Range(0, vues.Count).Where(champ.Main.ALui).ToArray(); int voisin = battu - 1, tireurs = siennes.Where(i => champ.Bataille.Troupes[i].Arme == ArmeDeTroupe.Tireurs).OrderByDescending(i => math.distance(vues[i].centre, breche)).First();
            OrdreInscrit o = null; for (var e = Ordonner(tireurs, () => Sur(OuvrageVise.Pan(voisin)), x => o = x); e.MoveNext();) yield return null; if (o.Ordre != OrdreDeTroupe.GARNIR || o.Cible != voisin) throw Faux("un clic droit sur le mur " + voisin + " ordonne « " + o.Ordre + " » " + o.Cible);
            var dedans = siennes.Where(i => vues[i].lieu == LieuDeTroupe.Dedans).ToArray(); if (dedans.Length < 2) throw Faux("la réserve n'a que " + dedans.Length + " troupes"); (garde, reserve) = (dedans[0], dedans[1]); int porte = Enumerable.Range(0, Murs.Place.Portes.Length).Where(k => Murs.Place.Portes[k] != null).OrderBy(k => math.distance(Murs.Place.Portes[k].Milieu, breche)).First();
            for (var e = Envoyer(garde, () => Sur(OuvrageVise.Porte(porte)), Murs.Place.Portes[porte].Milieu, 12, "à la porte"); e.MoveNext();) yield return null; for (var e = Approcher(); e.MoveNext();) yield return null;
            float2 derriere = Murs.Place.Pans[battu].Ou(Murs.Place.Pans[battu].Longueur / 2, 12); for (var e = Envoyer(reserve, () => SurLeSol(derriere, 14), derriere, 25, "derrière le mur battu"); e.MoveNext();) yield return null;
        }
        // Le joueur envoie sa réserve à la brèche, puis laisse le reste à son capitaine.
        static IEnumerator TenirLaBreche() { for (var e = Envoyer(reserve, () => Sur(Battu), breche, 15, "à la brèche"); e.MoveNext();) yield return null; for (var e = Confier(); e.MoveNext();) yield return null; }
        // La molette sur le signe de ce mur y mène, et la caméra se penche : les maisons n'en cachent plus le pied.
        static IEnumerator Approcher()
        {
            var signe = poste.Toile.GetComponentsInChildren<RectTransform>().Single(r => r.name == ReperesDeLaPlace.Nom(Battu)); float loin = math.distance(champ.Oeil.Vise, breche); for (var e = Rouler(Milieu(signe), 5); e.MoveNext();) yield return null; if (math.distance(champ.Oeil.Vise, breche) > loin * 0.5f) throw Faux("la molette sur le signe du mur mène de " + loin + " m à " + math.distance(champ.Oeil.Vise, breche) + " m de lui"); for (var e = Pencher(280); e.MoveNext();) yield return null;
        }
        // Un clic droit là envoie cette troupe à moins de `pres` mètres de ce point.
        static IEnumerator Envoyer(int troupe, Func<Vector2> la, float2 but, float pres, string ou)
        {
            OrdreInscrit o = null; for (var e = Ordonner(troupe, la, x => o = x); e.MoveNext();) yield return null; if (o.Ordre != OrdreDeTroupe.AVANCER || math.distance((float2)o.Vers.Value, but) > pres) throw Faux("un clic droit " + ou + " ordonne « " + o.Ordre + " » vers " + o.Vers); Debug.Log("CAPTURE siege : la troupe " + troupe + " va " + ou + ", en " + o.Vers);
        }
        static IEnumerator Defendre() { for (var e = Presser(PosteDeLaBataille.DEFENDRE); e.MoveNext();) yield return null; if (champ.Meneur.EnPause) throw Faux("« " + PosteDeLaBataille.DEFENDRE + " » ne lance pas le combat"); }
        static IEnumerator Conclure(bool tenue)
        {
            BatailleLue b = null; for (var e = Finir(x => b = x); e.MoveNext();) yield return null; if (b.Issue.Vainqueur == champ.Camp != tenue) throw Faux("la ville devait " + (tenue ? "tenir" : "tomber")); if (!champ.Terrain.Pan(battu).Perce) throw Faux("le mur battu est debout à la fin"); for (var e = Poser(1); e.MoveNext();) yield return null;
        }

        // ---------- Après ----------

        static IEnumerator LireLeBilan(bool tenue)
        {
            EngagementLu b = null; for (var e = RevenirALaCarte(x => b = x); e.MoveNext();) yield return null; var a = b.Assaut; if (b.PlacePrise == tenue || (a.Breches, a.Dommages.Pans) != (tenue ? (0, 1) : (1, 0))) throw Faux("le monde dit la place " + (b.PlacePrise ? "prise" : "tenue") + ", " + a.Breches + " murs percés avant l'assaut et " + a.Dommages.Pans + " pendant"); brulees = b.Assaut.Dommages.Brulees;
        }
        // Le joueur rentre dans la ville. Ce que le monde y dit abîmé se voit là où il le dit, et rien d'autre ne l'est ; la brèche est celle de la bataille.
        static IEnumerator Retrouver(bool tenue, Action<CiteDeMontagne> rendre)
        {
            CiteDeMontagne cite = null; for (var e = Entrer(x => cite = x); e.MoveNext();) yield return null; var lue = Servie(); if (lue.Maitre == EssaiDeBataille.MAISON != tenue) throw Faux("la ville est à « " + lue.Maitre + " »");
            var tombes = lue.Degats.Where(d => d.Genre == ClientCite.PAN && d.Reste <= 0).ToArray(); if (!tombes.Any(d => d.Rang == battu) || !cite.Pans.Where(p => p.Perce).Select(p => p.rang).OrderBy(k => k).SequenceEqual(tombes.Select(d => d.Rang).OrderBy(k => k))) throw Faux("murs par terre : " + string.Join(", ", cite.Pans.Where(p => p.Perce).Select(p => p.rang)) + " dans la ville, " + string.Join(", ", tombes.Select(d => d.Rang)) + " au monde, " + battu + " dans la bataille");
            foreach (var d in tombes) if (Loin(d, cite.PanDeVille(d.Rang).Milieu) > AU_MEME_ENDROIT) throw Faux("le mur " + d.Rang + " est percé en " + cite.PanDeVille(d.Rang).Milieu + ", le monde le dit en " + (d.X, d.Y)); if (math.distance(cite.PanDeVille(battu).Milieu, breche) > AU_MEME_ENDROIT) throw Faux("la brèche a bougé : " + breche + " dans la bataille, " + cite.PanDeVille(battu).Milieu + " dans la ville");
            foreach (var d in lue.Degats.Where(d => d.Genre == ClientCite.PORTE && d.Reste <= 0)) if (cite.PorteDeVille(d.Rang)?.Etat != EtatDePorte.Brisee) throw Faux("la porte « " + d.Nom + " » est entière"); if (lue.Ruines.Count < brulees || lue.Ruines.Any(r => cite.RuineSur(r.Lot) == null)) throw Faux(lue.Ruines.Count + " ruines au monde pour " + brulees + " maisons brûlées, ou l'une ne se voit pas");
            Debug.Log("CAPTURE siege : la brèche est en " + breche + " dans la bataille, dans la ville et au monde ; la ville est à " + lue.Maitre + ", " + brulees + " maisons brûlées"); for (var e = Regarder(cite, breche, 325, 17, 62); e.MoveNext();) yield return null; rendre(cite);
        }
        static double Loin(DegatLu d, float2 p) => math.distance(new double2(d.X, d.Y), p);
        static VilleDeMontagne Decor(CiteDeMontagne cite) => cite.GetComponent<VilleDeMontagne>();

        // « Entrer dans la ville », pressé sur la carte. Attend que la ville se dresse et, quand elle est assiégée, que l'ennemi soit devant.
        static IEnumerator Entrer(Action<CiteDeMontagne> rendre)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); for (var e = AttentesDeCapture.Jusqua(() => cabinet.Ville.Actif, () => "on ne peut pas entrer : " + cabinet.Ville.Phrase); e.MoveNext();) yield return null; GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, cabinet.Ville.Bouton); for (var e = ScenarioChambery.Dressee(); e.MoveNext();) yield return null; var cite = ScenarioChambery.Cite();
            for (var e = AttentesDeCapture.Jusqua(() => cite.Etat != null && (cite.Etat.Siege == null || cite.Siege != null && cite.Guet != null), () => "l'ennemi ne se montre pas devant la ville"); e.MoveNext();) yield return null; for (var e = Presenter(cite); e.MoveNext();) yield return null; rendre(cite);
        }
        // La ville comme le joueur la regarde : son écran posé, et rien qui la cache.
        static IEnumerator Presenter(CiteDeMontagne cite) { for (var e = ScenarioChambery.Montrer(Decor(cite)); e.MoveNext();) yield return null; for (var e = Remettre(cite); e.MoveNext();) yield return null; }
        // La brèche, ou ce qu'on y relève, du dehors.
        static IEnumerator Contempler(CiteDeMontagne cite) { for (var e = Presenter(cite); e.MoveNext();) yield return null; for (var e = Regarder(cite, breche, 325, 17, 62); e.MoveNext();) yield return null; }
        // Ce que le joueur doit trancher s'ouvre de soi-même, une fois, devant la ville : il le remet à plus tard pour la regarder.
        static IEnumerator Remettre(CiteDeMontagne cite)
        {
            var ecran = cite.GetComponent<PosteDeLaCite>().Ecran; for (var e = AttentesDeCapture.Jusqua(() => ecran.Etat.Decisions != null, () => "le monde ne dit pas ce qu'il y a à trancher"); e.MoveNext();) yield return null; for (var e = Attendre(0.4f); e.MoveNext();) yield return null;
            while (ecran.Fenetre.Ouverte) { GestesDeCapture.CliquerAuPointeur(ecran.Toile.worldCamera, ecran.Fenetre.Cadre.GetComponentsInChildren<Button>().Single(b => b.name == FenetreAChoix.PLUS_TARD)); for (var e = Attendre(0.4f); e.MoveNext();) yield return null; }
        }
        // Le fanion rouge du siège, en haut de l'écran de la ville, y mène le regard.
        static IEnumerator SuivreLAlerte(CiteDeMontagne cite)
        {
            var poste_ = cite.GetComponent<PosteDeLaCite>(); var oeil = Decor(cite).vue.GetComponent<CameraDeLaCite>(); AlerteLue alerte = null; for (var e = AttentesDeCapture.Jusqua(() => (alerte = poste_.Ecran.Alertes.Montrees.FirstOrDefault(a => a.Sorte == "siege")) != null, () => "aucune alerte ne dit le siège"); e.MoveNext();) yield return null;
            oeil.automatique = false; GestesDeCapture.CliquerAuPointeur(poste_.Toile.worldCamera, (RectTransform)poste_.Ecran.Alertes.Cadre.Find(alerte.Nom)); for (var e = Attendre(3); e.MoveNext();) yield return null; oeil.automatique = true; for (var e = Attendre(1); e.MoveNext();) yield return null;
        }
        static bool Voit(CiteDeMontagne cite, float2 ou) { var p = Decor(cite).vue.WorldToViewportPoint(new Vector3(ou.x, cite.Sol(ou.x, ou.y), ou.y)); return p.z > 0 && p.x > 0.1f && p.x < 0.9f && p.y > 0.1f && p.y < 0.9f; }
        static IEnumerator Regarder(CiteDeMontagne cite, float2 vise, float cap, float inclinaison, float distance) { var oeil = Decor(cite).vue.GetComponent<CameraDeLaCite>(); oeil.automatique = false; oeil.Aller(new Vector3(vise.x, 0, vise.y), cap, inclinaison, distance, true); yield return null; yield return null; oeil.automatique = true; for (var e = Attendre(2.5f); e.MoveNext();) yield return null; }
    }
}
