using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface.Editor;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.SceneManagement;

namespace ForgeLocal3D.Captures
{
    // Les gens de Chambéry, à la souris et contre le vrai service. La souris d'épreuve est celle de `chambery-batir`.
    //   1-rue        la ville au milieu du jour : cinq cents personnes dehors, et à chaque atelier les bras que le monde lui donne ;
    //   2-passant    un clic sur un forgeron à son enclume : son métier, son logis, ce que sa forge a fait hier, ce qu'il mange ;
    //   3-maison     un clic sur sa maison : tous ses foyers, et ceux qu'on voit dehors ;
    //   4-chantier   une maison qui monte a les ouvriers que le monde y paie, et un clic sur l'un d'eux le dit ;
    //   5-survol     la souris s'arrête sur la maison du forgeron : elle s'entoure et se nomme, sans clic ; plus loin, l'infobulle la suit ;
    //   6-charrette  une charrette roule en ville : ses roues ont tourné de ce qu'elle a avancé, et un clic sur elle dit qui la mène et ce qu'elle porte.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve de `/cite/metiers` ou de `/cite`, et échoue sinon.
    static class ScenarioGensDeChambery
    {
        const string SAVOIE = "grande-12"; const long CHAMBERY = 10433;
        const float MILIEU_DU_JOUR = 10.5f;
        static long forgeron = -1; static int maison = -1;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery-gens : " + raison);

        [ScenarioDeCapture("chambery-gens", "1-rue", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Rue(Camera camera)
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; // une épreuve sans fenêtre n'a jamais le focus
            GestesDeCapture.Deposer(PanneauLieu.DEFAULT_SERVICE_PORT, "{\"type\":\"choisir_depart\",\"maison\":\"" + SAVOIE + "\"}"); var e = ScenarioBatirChambery.Jouer(PanneauLieu.DEFAULT_SERVICE_PORT, 30); while (e.MoveNext()) yield return null;
            SceneManager.LoadScene(CiteDeMontagne.SCENE); yield return null; e = ScenarioChambery.Dressee(); while (e.MoveNext()) yield return null;
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); e = Peuplee(cite); while (e.MoveNext()) yield return null;
            var rues = cite.Rues; var m = Lus(cite); if (rues.Dehors < 500) throw Faux(rues.Dehors + " personnes dehors à " + rues.Heure + " h");
            var bras = rues.Peuple.Gens.Where(p => p.atelier >= 0).GroupBy(p => p.atelier).ToDictionary(g => g.Key, g => g.Count()); int Bras(int k) => bras.TryGetValue(k, out int n) ? n : 0;
            for (int k = 0; k < m.Ateliers.Count; k++) if (Bras(k) != (m.Ateliers[k].Ouvert ? m.Ateliers[k].Bras : 0)) throw Faux("l'atelier " + k + " (" + m.Ateliers[k].Usage + ") a " + Bras(k) + " bras dans la rue, " + m.Ateliers[k].Bras + " dans le monde");
            for (int k = 0; k < m.Boutiques.Count; k++) if (Bras(m.Ateliers.Count + k) != (m.Boutiques[k].Ouverte ? m.Boutiques[k].Foyers * 2 : 0)) throw Faux("la boutique du lot " + m.Boutiques[k].Lot + " n'a pas ses bras");
            if (bras.Count < 50) throw Faux("trop peu d'ateliers ouverts pour rien prouver : " + bras.Count); int etablis = rues.Peuple.Gens.Count(p => p.poste == "établi"); if (etablis < 25) throw Faux(etablis + " artisans seulement travaillent devant leur porte");
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(6, 0, 1), 78, 17, 46, true); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; int vus = DansLImage(cite, ville, 90); if (vus < 40) throw Faux("la place est vide : " + vus + " personnes à moins de quatre-vingt-dix mètres");
            Debug.Log("CAPTURE chambery-gens : jour " + m.Tick + ", " + rues.Peuple.Gens.Count + " personnes, " + rues.Dehors + " dehors, " + vus + " devant la caméra ; " + bras.Count + " ateliers et boutiques ouverts, " + bras.Values.Sum() + " bras, dont " + etablis + " devant leur porte"); yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "2-passant", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Passant(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); var rues = cite.Rues; rues.Heure = MILIEU_DU_JOUR; yield return null;
            var e = Montrer(cite, ville, p => p.metier == "forgerons" && p.poste == "établi", 13); while (e.MoveNext()) yield return null; var (lui, ecran) = vu; forgeron = lui.Cle; maison = lui.lot;
            e = ScenarioBatirChambery.Cliquer(ecran); while (e.MoveNext()) yield return null; for (var a = AttentesDeCapture.Jusqua(() => poste.Volet.Montree == poste.Pages.Passant, () => "le clic sur le forgeron n'ouvre pas sa page"); a.MoveNext();) yield return null; if (poste.Etat.Passant != forgeron) throw Faux("le clic choisit un autre que lui : " + ScenarioChambery.Ecrit(poste));
            // Sa page est ce que le monde sert de lui : son logis, ce que sa forge a fait hier, ce qu'il mange.
            var m = Lus(cite); var forge = m.Ateliers.Single(q => q.Lot == maison); if (!forge.Ouvert) throw Faux("sa forge n'a pas ouvert : l'épreuve n'a rien à montrer"); List<LigneDite> Dites() => MotsDesGens.DUnPassant(lui, rues.Suivre(forgeron, out _, out _, out string fait) ? fait : null, m, cite.Site, cite.Etat); if (Dites().Count < 4) throw Faux("trop peu à dire de lui : " + string.Join(", ", Dites().Select(l => l.Libelle)));
            for (var a = AttentesDeCapture.Jusqua(() => ScenarioChambery.Tait(poste, Dites()) == null, () => "sa page ne dit pas ce que le monde en sert : " + ScenarioChambery.Tait(poste, Dites())); a.MoveNext();) yield return null;
            string dit = ScenarioChambery.Ecrit(poste), mot = cite.Etat.Usages["forge"] + " : " + forge.Bras + " bras au travail hier, "; if (!dit.StartsWith("Forgeron / ", StringComparison.Ordinal) || !Dites().Any(l => l.Note != null && l.Note.Contains(mot))) throw Faux("sa page ne dit pas « " + mot + " » : " + dit); Debug.Log("CAPTURE chambery-gens : « " + dit + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "3-maison", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Maison(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (maison < 0) throw Faux("aucun forgeron n'a été choisi"); poste.Volet.Fermer(); yield return null;
            var b = cite.Maisons[maison]; var l = cite.Site.Lots[maison]; ScenarioBatirChambery.Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null; var emprise = b.maison.emprise; var toit = b.objet.transform.TransformPoint(new Vector3((emprise.x + emprise.z) / 2, (b.maison.hauteurDuMur + b.maison.hauteurDuFaite) / 2, (emprise.y + emprise.w) / 2));
            var e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(toit)); while (e.MoveNext()) yield return null; if (poste.Volet.Montree != poste.Pages.Maison || poste.Etat.Cible != (ClientCite.MAISON, maison)) throw Faux("le clic sur la maison " + maison + " choisit " + poste.Etat.Cible);
            var m = Lus(cite); var servie = m.Logis.Single(q => q.Lot == maison); string dit = ScenarioChambery.Ecrit(poste), quoi = cite.Etat.Niveaux[servie.Niveau - 1]; if (!dit.StartsWith(cite.Etat.Usages["forge"] + " / ", StringComparison.Ordinal) || !dit.Contains(quoi)) throw Faux("sa page ne dit pas « " + quoi + " » : " + dit);

            // Ses habitants : tous ses foyers, et ceux qu'on voit dehors, un par ligne.
            e = ScenarioBatirChambery.Onglet(poste, PagesDeLaVille.HABITANTS); while (e.MoveNext()) yield return null; string foyers = MotsDuLivre.Compter(servie.Foyers, "foyer", "foyers"), habitants = TexteDuMonde.Nombre(servie.Foyers * 5) + " habitants"; var lignes = MotsDesGens.DUneMaison(maison, cite.Rues.Peuple.Foyers(maison), m, cite.Etat); if (lignes.All(l => l.Libelle != "Forgerons")) throw Faux("aucun forgeron ne loge dans sa forge");
            for (var a = AttentesDeCapture.Jusqua(() => { dit = ScenarioChambery.Ecrit(poste); return dit.Contains(foyers) && dit.Contains(habitants) && ScenarioChambery.Tait(poste, lignes) == null; }, () => "ses habitants : « " + dit + " » ; " + ScenarioChambery.Tait(poste, lignes)); a.MoveNext();) yield return null;
            int dehors = cite.Rues.DehorsDe(maison).Count(); if (dehors == 0 || !dit.Contains("Dehors à cette heure") || ScenarioChambery.Rangees(poste).All(x => x.nom != "Forgeron")) throw Faux(dehors + " des siens sont dehors, et sa page dit « " + dit + " »"); Debug.Log("CAPTURE chambery-gens : « " + dit + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "4-chantier", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Chantier(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); poste.Volet.Fermer();
            var l = cite.Site.Lots.Where(x => cite.Libre(x) && x.Quartier == "bourg" && x.Etages == 2 && x.Usage != "etable").OrderByDescending(x => x.Largeur * x.Fond).First(); GestesDeCapture.Deposer(cite.port, ClientCite.Batir(SAVOIE, CHAMBERY, l.Rang, "logis")); IEnumerator e;
            for (int j = 0; j < 40 && !(cite.Chantiers.FirstOrDefault()?.Etapes[1].Monte > 0.4); j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; }
            e = Peuplee(cite); while (e.MoveNext()) yield return null; var rues = cite.Rues; var servi = ScenarioBatirChambery.Lue(cite).Chantiers.Single(); var eux = rues.Peuple.Gens.Where(p => p.chantier != null && p.chantier.lot == l.Rang).ToList();
            if (servi.Lot != l.Rang || servi.Bras < 4) throw Faux("le monde ne bâtit pas sur le lot " + l.Rang + " : " + servi.Bras + " bras"); if (eux.Count != servi.Bras) throw Faux(eux.Count + " ouvriers dans la rue pour " + servi.Bras + " bras payés");
            int dehors = eux.Count(p => rues.Suivre(p.Cle, out _, out var i, out _) && i.dehors); if (dehors < servi.Bras * 0.6f) throw Faux(dehors + " ouvriers dehors sur " + servi.Bras);
            e = Montrer(cite, ville, p => p.chantier != null && p.chantier.lot == l.Rang, 24); while (e.MoveNext()) yield return null; var (lui, ecran) = vu; e = ScenarioBatirChambery.Cliquer(ecran); while (e.MoveNext()) yield return null;
            var travail = new[] { new LigneDite { Libelle = "Travaille au chantier", Mesures = new[] { "d'une maison" }, Note = "Payé en grain à la journée." } }; for (var a = AttentesDeCapture.Jusqua(() => poste.Etat.Passant != null && ScenarioChambery.Tait(poste, travail) == null, () => "le clic sur un ouvrier ne dit pas qui le paie : " + ScenarioChambery.Tait(poste, travail)); a.MoveNext();) yield return null;
            Debug.Log("CAPTURE chambery-gens : jour " + cite.Etat.Tick + ", " + servi.EtapeDite + ", " + servi.Bras + " bras payés, " + dehors + " dehors ; « " + ScenarioChambery.Ecrit(poste) + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "5-survol", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Survol(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (maison < 0) throw Faux("aucun forgeron n'a été choisi"); poste.Volet.Fermer(); yield return null;
            var b = cite.Maisons[maison]; var l = cite.Site.Lots[maison]; ScenarioBatirChambery.Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null; var emprise = b.maison.emprise; var toit = b.objet.transform.TransformPoint(new Vector3((emprise.x + emprise.z) / 2, (b.maison.hauteurDuMur + b.maison.hauteurDuFaite) / 2, (emprise.y + emprise.w) / 2));
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; if (Bulle(poste) != null) throw Faux("la souris est hors de l'écran, et il dit « " + Bulle(poste) + " »");
            // Là où la souris s'arrête, sans presser : la maison se nomme avec ses foyers, et rien n'est choisi.
            var m = Lus(cite); var servie = m.Logis.Single(q => q.Lot == maison); string nom = MotsDesTravaux.Nommer(cite.Etat, servie.Niveau, servie.Usage), foyers = "Foyers : " + servie.Foyers; InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = ville.vue.WorldToScreenPoint(toit) });
            for (var a = AttentesDeCapture.Jusqua(() => Bulle(poste) is string dit && dit.StartsWith(nom, StringComparison.Ordinal) && dit.Contains(foyers), () => "la souris sur la maison " + maison + " dit « " + Bulle(poste) + " », pas « " + nom + ", " + foyers + " »"); a.MoveNext();) yield return null;
            if (poste.Etat.Cible != null || poste.Volet.Montree != null) throw Faux("la souris choisit sans clic"); if (!GameObject.Find("Contour survolé").GetComponent<MeshRenderer>().enabled) throw Faux("la maison sous la souris ne s'entoure pas"); Debug.Log("CAPTURE chambery-gens : la souris dit « " + Bulle(poste).Replace("\n", " / ") + " »"); yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "6-charrette", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Charrette(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); poste.Volet.Fermer(); var rues = cite.Rues; var elles = rues.Peuple.Charrettes; if (elles.Count < 3) throw Faux(elles.Count + " charrettes dans la journée"); Allant A(Charrette c, float h) { int k = 0; return c.Voir(PeupleDeLaCite.A(h), ref k); }
            // L'heure où l'une d'elles, chargée, roule au plus près de la halle : la place est nue, rien ne la cache.
            Vector3 halle = rues.Lieux.Halle[0].ou; Charrette elle = null; float heure = 0, mieux = 45; foreach (var c in elles) for (float h = 8; h < 18; h += 0.04f) { var a = A(c, h); float d = Vector3.Distance(a.ou, halle); if (a.roule != null && a.nombre > 0 && a.allure > 1 && d < mieux && A(c, h + 0.03f).roule == a.roule) { mieux = d; elle = c; heure = h; } }
            if (elle == null) throw Faux("aucune charrette chargée ne passe près de la halle"); rues.Heure = heure; yield return null; yield return null; int montrees = rues.Attelages.Dehors; if (montrees < 2) throw Faux(montrees + " charrettes dehors à " + heure + " h");
            // Celles que l'écran montre, une seconde plus tard : chacune a roulé, et ses roues avec elle.
            var moyeux = ville.GetComponentsInChildren<Transform>().Where(t => t.name == "Roue gauche").ToList(); var places = moyeux.Select(t => (t.position, t.rotation)).ToList(); for (float fin = Time.realtimeSinceStartup + 1; Time.realtimeSinceStartup < fin;) yield return null;
            int roulent = 0; for (int k = 0; k < moyeux.Count; k++) { float fait = Vector3.Distance(moyeux[k].position, places[k].position); if (fait < 0.5f) continue; roulent++; float tour = Quaternion.Angle(moyeux[k].rotation, places[k].rotation), juste = fait / Attelage.ROUE * Mathf.Rad2Deg; if (Mathf.Abs(tour - (juste > 180 ? 360 - juste : juste)) > 12) throw Faux("une roue a tourné de " + tour + "° pour " + fait + " m"); }
            if (roulent == 0) throw Faux("aucune charrette ne roule à " + heure + " h");
            // L'heure s'arrête : la souris a le temps de la rejoindre.
            rues.Arretee = true; yield return null; var e = Montrer(cite, ville, p => p == elle.meneur, 13); while (e.MoveNext()) yield return null; var (lui, ecran) = vu; e = ScenarioBatirChambery.Cliquer(ecran); while (e.MoveNext()) yield return null;
            var m = Lus(cite); List<LigneDite> Dites() => MotsDesGens.DUnPassant(lui, rues.Suivre(lui.Cle, out _, out _, out string fait) ? fait : null, m, cite.Site, cite.Etat); string porte = "Sa charrette porte aujourd'hui " + string.Join(", puis ", elle.Dites) + "."; if (!Dites().Any(l => l.Note == porte)) throw Faux("sa page ne dit pas « " + porte + " »");
            for (var a = AttentesDeCapture.Jusqua(() => poste.Etat.Passant == lui.Cle && ScenarioChambery.Tait(poste, Dites()) == null, () => "le clic sur une charrette ne dit pas qui la mène : " + ScenarioChambery.Tait(poste, Dites()) + " ; " + ScenarioChambery.Ecrit(poste)); a.MoveNext();) yield return null;
            Debug.Log("CAPTURE chambery-gens : " + elles.Count + " charrettes, " + montrees + " dehors, " + roulent + " qui roulent ; « " + ScenarioChambery.Ecrit(poste) + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue; rues.Arretee = false;
        }
        // Ce que dit l'infobulle, ligne à ligne ; nul si elle ne se montre pas.
        static string Bulle(PosteDeLaCite poste) { var t = poste.Toile.transform.Find("Infobulle"); return t == null || !t.gameObject.activeSelf ? null : string.Join("\n", DefautsDeLEcran.Textes(t).Where(x => x.name != "Valeur").Select(x => { int k = x.transform.GetSiblingIndex(); var v = k + 1 < t.childCount ? t.GetChild(k + 1) : null; return x.name == "Libellé" && v != null && v.gameObject.activeSelf && v.name == "Valeur" && v.GetComponent<UnityEngine.UI.Text>().text.Length > 0 ? x.text + " : " + v.GetComponent<UnityEngine.UI.Text>().text : x.text; })); }

        // ---------- La rue, le monde ----------

        internal static MetiersLus Lus(CiteDeMontagne cite)
        {
            int port = cite.port; var l = Task.Run(() => { using (var c = new ClientMetiers(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence);
        }

        // Attend que la rue montre les métiers et les chantiers du jour servi, puis la met au milieu du jour.
        internal static IEnumerator Peuplee(CiteDeMontagne cite)
        {
            long tick = Lus(cite).Tick; cite.Rues.Relire(); for (var a = AttentesDeCapture.Jusqua(() => { if (cite.Rues.Absence != null) throw Faux(cite.Rues.Absence); return cite.Rues.Metiers != null && cite.Rues.Metiers.Tick >= tick && cite.Rues.Prete; }, () => "la rue ne montre pas le jour " + tick); a.MoveNext();) yield return null;
            cite.Rues.Heure = MILIEU_DU_JOUR; for (float fin = Time.realtimeSinceStartup + 1; Time.realtimeSinceStartup < fin;) yield return null; // le temps que chacun paraisse
        }

        // Ceux que la caméra a devant elle, à moins de `loin` mètres, derrière un mur ou non.
        static int DansLImage(CiteDeMontagne cite, VilleDeMontagne ville, float loin) => cite.Rues.Peuple.Gens.Count(p => { if (!cite.Rues.Suivre(p.Cle, out _, out var i, out _) || !i.dehors) return false; var e = ville.vue.WorldToViewportPoint((Vector3)i.ou + Vector3.up); return e.z > 0 && e.z < loin && e.x > 0 && e.x < 1 && e.y > 0 && e.y < 1; });

        // Cherche d'où l'un d'eux se voit, sans mur entre lui et la caméra, et y va. Il se tient sur place : la souris a le temps de le rejoindre.
        static (Personne p, Vector2 ecran) vu;
        static IEnumerator Montrer(CiteDeMontagne cite, VilleDeMontagne ville, Func<Personne, bool> qui, float loin)
        {
            var rues = cite.Rues; var camera = ville.vue.GetComponent<CameraDeLaCite>(); int eux = 0, dedans = 0, caches = 0, partis = 0, hors = 0, derriere = 0; float pixel = 2 * Mathf.Tan(ville.vue.fieldOfView * Mathf.Deg2Rad / 2) / ville.vue.pixelHeight;
            foreach (var p in rues.Peuple.Gens.Where(qui))
            {
                eux++; if (!rues.Suivre(p.Cle, out _, out var i, out _) || !i.dehors) { dedans++; continue; } Vector3 corps = (Vector3)i.ou + Vector3.up * rues.Taille(p) * 0.6f; bool Vue(Vector3 oeil) { cite.Viser(new Ray(oeil, (corps - oeil).normalized), null, out float mur); return mur > Vector3.Distance(oeil, corps); }
                // La caméra n'est pas collée à une façade : on le voit aussi de deux mètres à côté, et d'un peu plus haut.
                bool Degagee(Vector3 oeil, Quaternion r) => Vue(oeil) && Vue(oeil + r * Vector3.left * 2) && Vue(oeil + r * Vector3.right * 2) && Vue(oeil + Vector3.up * 1.5f);
                foreach (int inclinaison in new[] { 16, 26, 38 })
                    for (int cap = 10; cap < 370; cap += 20)
                    {
                        var vise = new Vector3(i.ou.x, ville.Sol.Hauteur(i.ou.x, i.ou.z) + 1.5f, i.ou.z); var tour = Quaternion.Euler(inclinaison, cap, 0); if (!Degagee(vise - tour * Vector3.forward * loin, tour)) { caches++; continue; }
                        camera.Aller(new Vector3(i.ou.x, 0, i.ou.z), cap, inclinaison, loin, true); for (int k = 0; k < 3; k++) yield return null; if (!rues.Suivre(p.Cle, out _, out var ici, out _) || !ici.dehors || Vector3.Distance(ici.ou, i.ou) > 0.05f) { partis++; goto suivant; }
                        Vector3 e = ville.vue.WorldToScreenPoint(corps), part = ville.vue.WorldToViewportPoint(corps); if (part.z <= 0 || !ScenarioBatirChambery.AuJour(part) || ScenarioBatirChambery.Couvert(e)) { hors++; continue; }
                        var rayon = ville.vue.ScreenPointToRay(e); cite.Viser(rayon, null, out float mur); if (rues.Viser(rayon, mur, pixel) != p) { derriere++; continue; } vu = (p, e); yield break;
                    }
                suivant:;
            }
            throw Faux("aucun d'eux ne se voit : " + eux + " personnes, " + dedans + " à l'abri, " + partis + " en marche ; " + caches + " angles derrière un mur, " + hors + " sous un panneau, " + derriere + " derrière un autre");
        }
    }
}
