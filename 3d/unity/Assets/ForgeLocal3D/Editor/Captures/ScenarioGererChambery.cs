using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;

namespace ForgeLocal3D.Captures
{
    // Gérer Chambéry, à la souris et contre le vrai service. La souris d'épreuve est celle de `chambery-batir`.
    //   1-livre      les métiers, la halle et le grain, page après page : le pain manque faute de farine, et la farine faute de moulins ; un clic sur
    //                la ligne de la farine mène au moulin ;
    //   2-consigne   les consignes : les meuniers d'abord, et les syndics n'ouvrent plus d'atelier ; au jour suivant le moulin a des
    //                bras de plus, et il fait plus de farine ;
    //   3-devis      « Construire », un clic sur une parcelle de la berge, « Moulin » : ce qu'il ferait à cette place, avant de le bâtir ;
    //   4-meunier    « Bâtir » : le moulin se lève, un foyer de meuniers y loge ; le meunier porte sa farine à la halle et revient au moulin
    //                avec du grain, et un clic sur lui le dit ;
    //   5-farine     « Meuniers » mène au nouveau moulin, « Farine » à la halle, où la sienne est arrivée ; tous les fours cuisent, plus
    //                de gens ont du pain.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve du monde, et échoue sinon.
    static class ScenarioGererChambery
    {
        const string SAVOIE = "grande-12", MOULIN = "moulin", FARINE = "farine", PAIN = "pain"; const long CHAMBERY = 10433;
        const int AVANT = 10; // les jours qu'il faut au grenier pour payer un chantier
        static int lot = -1; static LivreLu depart; static AtelierPrevu prevu;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery-gerer : " + raison);

        [ScenarioDeCapture("chambery-gerer", "1-livre", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Livre(Camera camera)
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; // une épreuve sans fenêtre n'a jamais le focus
            GestesDeCapture.Deposer(PanneauLieu.DEFAULT_SERVICE_PORT, "{\"type\":\"choisir_depart\",\"maison\":\"" + SAVOIE + "\"}"); var e = ScenarioBatirChambery.Jouer(PanneauLieu.DEFAULT_SERVICE_PORT, AVANT); while (e.MoveNext()) yield return null;
            SceneManager.LoadScene(CiteDeMontagne.SCENE); yield return null; e = ScenarioChambery.Dressee(); while (e.MoveNext()) yield return null;
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => poste.Plan != null && !poste.Voilee, () => "l'écran de la ville ne s'ouvre pas"); a.MoveNext();) yield return null;

            // Page après page, ce qui s'écrit est ce que le monde dit aujourd'hui.
            e = ScenarioBatirChambery.Ouvrir(poste, PagesDeLaVille.METIERS); while (e.MoveNext()) yield return null; depart = Lu(cite);
            foreach (var (page, onglet, lignes) in new[] { (PagesDeLaVille.METIERS, PagesDeLaVille.METIERS, MotsDuLivre.DesMetiers(depart)), (PagesDeLaVille.METIERS, PagesDeLaVille.MATIERES, MotsDuLivre.DesMatieres(depart)), (PagesDeLaVille.GRAIN, PagesDeLaVille.HABITANTS, MotsDuLivre.DuPanier(depart)), (PagesDeLaVille.GRAIN, PagesDeLaVille.GRENIER, MotsDuLivre.DuGrenier(depart)), (PagesDeLaVille.METIERS, PagesDeLaVille.HALLE, MotsDuLivre.DeLaHalle(depart)) })
            {
                e = ScenarioBatirChambery.Ouvrir(poste, page, onglet); while (e.MoveNext()) yield return null; Juste(poste, page == PagesDeLaVille.GRAIN ? lignes.Skip(1) : lignes); if (page == PagesDeLaVille.GRAIN && !ScenarioChambery.Ecrit(poste).Contains(lignes[0].Mesures[0])) throw Faux("la page « " + onglet + " » ne dit pas ce qu'il y a : " + lignes[0].Mesures[0]);
            }
            foreach (string bien in new[] { PAIN, FARINE }) if (Bien(depart, bien).Cause?.Usage != MOULIN) throw Faux("le moulin n'est pas ce qui manque pour « " + bien + " » : l'épreuve n'a rien à montrer"); if (depart.Bras.Any(b => b.Renfort > 0)) throw Faux("la ville prête déjà la main");

            // La ligne de la farine mène au moulin : il se voit, à côté du volet, entouré.
            string ligne = Bien(depart, FARINE).Nom; e = Mener(cite, poste, ligne); while (e.MoveNext()) yield return null; var ou = Bien(depart, FARINE).Cause.Lieux[0]; var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; Visible(cite, ville, ou);
            Debug.Log("CAPTURE chambery-gerer : jour " + depart.Tick + ", « " + string.Join(" ", ScenarioChambery.Rangees(poste).Single(x => x.nom == ligne).dits) + " » mène à « " + ou.Nom + " »"); yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "2-consigne", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Consigne(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var avant = ScenarioGensDeChambery.Lus(cite).Ateliers.Single(a => a.Usage == MOULIN);
            string meuniers = depart.DAbord.Choix.Single(c => c.valeur == MOULIN).nom, ateliers = depart.Syndics.Choix.Single(c => c.valeur == "ateliers").nom; if (!depart.Syndics.Valeur.Contains("ateliers")) throw Faux("les syndics n'ouvrent déjà plus d'atelier");
            var o = ScenarioBatirChambery.Ouvrir(poste, PagesDeLaVille.CONSIGNES); while (o.MoveNext()) yield return null; foreach (string carte in new[] { meuniers, ateliers }) { o = ScenarioBatirChambery.Presser(poste, carte, poste.Volet.Cadre); while (o.MoveNext()) yield return null; }
            // Une consigne part après l'autre ; l'écran relit la ville à chaque reçu.
            for (var a = AttentesDeCapture.Jusqua(() => poste.Etat.Livre?.DAbord.Demain != null && poste.Etat.Livre.Syndics.Demain != null, () => "les consignes ne partent pas : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null; var demain = Lu(cite); if (demain.DAbord.Demain != MOULIN || demain.Syndics.Demain?.Contains("ateliers") != false || demain.Syndics.Demain.Count != depart.Syndics.Valeur.Count - 1) throw Faux("le monde n'a pas reçu les consignes : « " + demain.DAbord.Demain + " », " + string.Join(", ", demain.Syndics.Demain ?? new List<string> { "rien" }));
            yield return null; yield return null; string Carte(string nom) => string.Join(" ", DefautsDeLEcran.Textes(ScenarioChambery.Bouton(poste, nom, poste.Volet.Cadre).transform).Select(t => t.text)); if (!Carte(meuniers).Contains("dès demain") || !Carte(ateliers).Contains("laissé")) throw Faux("les cartes ne disent pas les consignes données : « " + Carte(meuniers) + " », « " + Carte(ateliers) + " »");

            // Au jour suivant, la ville la suit : des paysans prêtent la main au moulin, et il fait plus de farine.
            o = ScenarioBatirChambery.Jouer(cite.port, 1); while (o.MoveNext()) yield return null; o = ScenarioBatirChambery.Suivre(cite); while (o.MoveNext()) yield return null; for (var a = AttentesDeCapture.Jusqua(() => poste.AJour, () => "les consignes ne suivent pas le monde"); a.MoveNext();) yield return null; var l = Lu(cite); var apres = ScenarioGensDeChambery.Lus(cite).Ateliers.Single(a => a.Usage == MOULIN);
            if (l.DAbord.Valeur != MOULIN || l.DAbord.Demain != null || l.Syndics.Valeur.Contains("ateliers")) throw Faux("la ville ne suit pas la consigne"); if (apres.Renfort < 1 || !(apres.FaitKg > avant.FaitKg * 1.2)) throw Faux("la consigne ne change rien au moulin : " + avant.FaitKg + " puis " + apres.FaitKg + " kg par jour, " + apres.Renfort + " foyers prêtés");
            if (Bien(l, PAIN).Couverture <= Bien(depart, PAIN).Couverture) throw Faux("le pain n'y gagne rien");
            Debug.Log("CAPTURE chambery-gerer : jour " + l.Tick + ", « " + meuniers + " » d'abord : " + avant.FaitKg.ToString("0") + " puis " + apres.FaitKg.ToString("0") + " kg de farine par jour, du pain pour " + Bien(depart, PAIN).Couverture.ToString("P0") + " puis " + Bien(l, PAIN).Couverture.ToString("P0") + " des habitants");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "3-devis", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Devis(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; string usage = cite.Etat.Usages[MOULIN];
            var b = ScenarioBatirChambery.Presser(poste, BarreDeLaCite.BATIR); while (b.MoveNext()) yield return null; if (poste.Volet.Montree?.Nom != PagesDeLaVille.TRAVAUX || !poste.Construit) throw Faux("le mode construction ne s'ouvre pas");

            // Loin de la rivière, le monde refuse le moulin et dit pourquoi ; sur la berge, la page dit ce qu'il y ferait. Une ruine n'est pas une parcelle nue.
            var libres = cite.Site.Lots.Where(l => cite.Libre(l) && cite.RuineSur(l.Rang) == null).ToList(); var possibles = libres.Select(x => (x, d: Deviser(cite, x.Rang))).ToList(); var refuse = possibles.First(p => p.d.Refus != null && p.x.Quartier == "bourg"); var berge = possibles.Where(p => p.d.Refus == null).OrderByDescending(p => p.d.Atelier.UtileKgParJour).First(); lot = berge.x.Rang; prevu = berge.d.Atelier;
            var e = Choisir(cite, ville, poste, refuse.x, usage); while (e.MoveNext()) yield return null; string refus = MotsDesTravaux.Refus(refuse.d.Refus); for (var a = AttentesDeCapture.Jusqua(() => ScenarioChambery.Ecrit(poste).Contains(refus) && !ScenarioBatirChambery.Prete(poste, MotsDesTravaux.BATIR), () => "la page ne dit pas pourquoi le moulin ne peut pas se bâtir là : « " + ScenarioChambery.Ecrit(poste) + " » sans « " + refus + " »"); a.MoveNext();) yield return null;
            e = Choisir(cite, ville, poste, berge.x, usage); while (e.MoveNext()) yield return null; var lignes = MotsDesTravaux.DuCout(berge.d, cite.Etat).Concat(MotsDesTravaux.DesEffets(berge.d.Effets)).Concat(MotsDesTravaux.DeLAtelier(prevu)).ToList(); for (var a = AttentesDeCapture.Jusqua(() => ScenarioChambery.Tait(poste, lignes) == null && ScenarioBatirChambery.Prete(poste, MotsDesTravaux.BATIR), () => "la page ne dit pas ce que le moulin ferait : " + ScenarioChambery.Tait(poste, lignes)); a.MoveNext();) yield return null;
            string dit = ScenarioChambery.Ecrit(poste); if (!dit.Contains(MotsDuLivre.Peser(prevu.KgParJour) + " par jour")) throw Faux("le devis ne dit pas la farine qu'il ferait : " + dit);
            Debug.Log("CAPTURE chambery-gerer : " + possibles.Count(p => p.d.Refus == null) + " parcelles libres au bord de l'eau sur " + libres.Count + " ; lot " + refuse.x.Rang + " : « " + refus + " » ; lot " + lot + " : « " + dit + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "4-meunier", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Meunier(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (lot < 0) throw Faux("aucune parcelle n'a été choisie"); yield return null;
            var e = ScenarioBatirChambery.Commander(cite, poste, MotsDesTravaux.BATIR); while (e.MoveNext()) yield return null; if (!ScenarioBatirChambery.Lue(cite).Promis.Contains((ClientCite.MAISON, lot))) throw Faux("le monde n'a pas reçu l'ordre");
            for (int j = 0; j < 40 && cite.MaisonSur(lot) == null; j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; }
            if (cite.MaisonSur(lot)?.Usage != MOULIN) throw Faux("le moulin ne se bâtit pas"); e = ScenarioBatirChambery.Presser(poste, BarreDeLaCite.BATIR); while (e.MoveNext()) yield return null; if (poste.Volet.Montree != null) throw Faux("le mode construction ne se ferme pas");

            // Ce qu'il fait est ce que disait le devis, pour autant de foyers qu'il en a ; ses gens sont dans les rues.
            e = ScenarioGensDeChambery.Peuplee(cite); while (e.MoveNext()) yield return null; var rues = cite.Rues; var m = ScenarioGensDeChambery.Lus(cite); int k = m.Ateliers.FindIndex(a => a.Lot == lot); if (k < 0 || !m.Ateliers[k].Ouvert) throw Faux("le nouveau moulin ne travaille pas"); var lui = m.Ateliers[k];
            if (Math.Abs(lui.FaitKg / lui.Foyers - prevu.KgParJour / prevu.Foyers) > prevu.KgParJour * 0.02) throw Faux("le devis promettait " + prevu.KgParJour + " kg par jour pour " + prevu.Foyers + " foyer, le moulin en fait " + lui.FaitKg + " à " + lui.Foyers);
            var bras = rues.Peuple.Gens.Where(p => p.atelier == k).ToList(); var siens = bras.Where(p => p.metier == m.Ateliers[k].Metier).ToList(); var pretes = bras.Except(siens).ToList(); if (bras.Count != lui.Bras || siens.Count == 0 || siens.Any(p => p.lot != lot) || pretes.Count * lui.Foyers != lui.Renfort * lui.Bras) throw Faux(siens.Count + " meuniers et " + pretes.Count + " paysans pour les " + lui.Bras + " bras de " + lui.Foyers + " foyers, dont " + lui.Renfort + " prêtés");

            // Un jour du meunier : il sort avec sa farine, la pose à la halle, rentre au moulin avec du grain. Ceux que la ville lui prête, s'ils
            // logent ailleurs, viennent le matin.
            var porte = rues.Lieux.Portes[lot].ou; string attendu = "Porte la farine à la halle"; int voyages = 0; var venus = new HashSet<long>(); Personne meunier = siens.First(p => p.poste == "halle"); float sortie = -1;
            for (float h = PeupleDeLaCite.LEVER; h < 19; h += 0.03f)
            {
                rues.Heure = h; yield return null; foreach (var p in pretes) if (p.lot != lot && rues.Suivre(p.Cle, out _, out var i, out string va) && i.dehors && va == "Va prêter la main" && Vector3.Distance(i.ou, porte) < 7) venus.Add(p.Cle);
                if (!rues.Suivre(meunier.Cle, out _, out var la, out string fait) || !la.dehors || !fait.StartsWith(attendu, StringComparison.Ordinal)) continue; float loin = Vector3.Distance(la.ou, porte);
                if (attendu.StartsWith("Porte", StringComparison.Ordinal)) { if (loin < 9) continue; if (sortie < 0) sortie = h; attendu = "À la halle"; } else if (attendu.StartsWith("À la halle", StringComparison.Ordinal)) { if (rues.Lieux.Halle.Min(q => Vector3.Distance(q.ou, la.ou)) > 1) throw Faux("le meunier pèse sa farine loin de la halle"); attendu = "Apporte du grain au moulin"; } else if (loin < 7) { voyages++; attendu = "Porte la farine à la halle"; }
            }
            if (sortie < 0 || voyages == 0) throw Faux("le meunier ne porte pas sa farine à la halle, ou n'en revient pas : il en était à « " + attendu + " »"); if (venus.Count != pretes.Count(p => p.lot != lot)) throw Faux(venus.Count + " paysans venus au moulin sur " + pretes.Count(p => p.lot != lot));

            // On le prend à sa première sortie : le clic dit qui il est.
            rues.Heure = sortie; yield return null;
            e = Approcher(cite, ville, meunier); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Cliquer(() => Ecran(cite, ville, meunier)); while (e.MoveNext()) yield return null;
            string Fait() => rues.Suivre(meunier.Cle, out _, out _, out string fait) ? fait : null; for (var a = AttentesDeCapture.Jusqua(() => poste.Etat.Passant == meunier.Cle && ScenarioChambery.Tait(poste, MotsDesGens.DUnPassant(meunier, Fait(), m, cite.Site, cite.Etat)) == null, () => "le clic sur le meunier ne dit pas ce qu'il est : " + ScenarioChambery.Tait(poste, MotsDesGens.DUnPassant(meunier, Fait(), m, cite.Site, cite.Etat))); a.MoveNext();) yield return null;
            string dit = ScenarioChambery.Ecrit(poste), ouvrage = cite.Etat.Usages[MOULIN] + " : " + TexteDuMonde.Nombre(lui.Bras) + " bras au travail hier, " + MotsDuLivre.Peser(lui.FaitKg) + " de farine."; if (!dit.StartsWith("Meunier / ", StringComparison.Ordinal) || !dit.Contains("Porte la farine à la halle")) throw Faux("la page du meunier dit « " + dit + " »"); if (!MotsDesGens.DUnPassant(meunier, null, m, cite.Site, cite.Etat).Any(x => x.Note != null && x.Note.Contains(ouvrage))) throw Faux("la page du meunier ne dit pas « " + ouvrage + " »");
            Debug.Log("CAPTURE chambery-gerer : jour " + m.Tick + ", moulin du lot " + lot + ", " + lui.Foyers + " foyers dont " + lui.Renfort + " prêtés, " + lui.FaitKg.ToString("0") + " kg par jour, " + voyages + " voyages du meunier à la halle, " + venus.Count + " paysans venus d'ailleurs ; « " + dit + " »");
            rues.Arretee = true; var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "5-farine", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Farine(Camera camera)
        {
            const int DEUX_SEMAINES = 14; var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); cite.Rues.Arretee = false; yield return null;
            var e = ScenarioBatirChambery.Jouer(cite.port, DEUX_SEMAINES); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Ouvrir(poste, PagesDeLaVille.METIERS, PagesDeLaVille.METIERS); while (e.MoveNext()) yield return null;

            // Clic après clic, la ligne des meuniers mène d'un moulin à l'autre : au nouveau aussi.
            var l = Lu(cite); var meuniers = l.Bras.Single(b => b.Usage == MOULIN); int rang = meuniers.Lieux.FindIndex(x => x.Lot == lot); if (rang < 0) throw Faux("la ligne des meuniers ne mène pas au nouveau moulin"); for (int n = 0; n <= rang; n++) { e = Mener(cite, poste, meuniers.Nom); while (e.MoveNext()) yield return null; } Visible(cite, ville, meuniers.Lieux[rang]);
            e = ScenarioBatirChambery.Onglet(poste, PagesDeLaVille.HALLE); while (e.MoveNext()) yield return null; var farine = Bien(l, FARINE); Juste(poste, MotsDuLivre.DeLaHalle(l));
            if (farine.Cause != null || farine.StockKg <= 0 || !(farine.EntreKg > Bien(depart, FARINE).EntreKg * 1.2)) throw Faux("la farine n'arrive pas à la halle : " + Bien(depart, FARINE).EntreKg + " puis " + farine.EntreKg + " kg entrés, " + farine.StockKg + " kg en halle");
            var fours = l.Bras.Single(b => b.Usage == "four"); var alors = depart.Bras.Single(b => b.Usage == "four"); if (fours.Ouverts != fours.Ateliers || alors.Ouverts >= fours.Ouverts || !(Bien(l, PAIN).Couverture > Bien(depart, PAIN).Couverture * 1.5)) throw Faux(alors.Ouverts + " puis " + fours.Ouverts + " fours ouverts sur " + fours.Ateliers + ", du pain pour " + Bien(depart, PAIN).Couverture + " puis " + Bien(l, PAIN).Couverture);

            // Elle ne manque plus : sa ligne mène à la halle, où elle attend le four.
            e = Mener(cite, poste, farine.Nom); while (e.MoveNext()) yield return null; var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; Visible(cite, ville, farine.Lieux[0]);
            Debug.Log("CAPTURE chambery-gerer : jour " + l.Tick + ", " + farine.EntreKg.ToString("0") + " kg de farine entrés en " + l.Jours + " jours, " + farine.StockKg.ToString("0") + " kg en halle ; " + alors.Ouverts + " puis " + fours.Ouverts + " fours ouverts, du pain pour " + Bien(depart, PAIN).Couverture.ToString("P0") + " puis " + Bien(l, PAIN).Couverture.ToString("P0") + " des habitants"); yield return ville.vue;
        }

        // ---------- Les pages ----------

        static LivreLu Lu(CiteDeMontagne cite) { int port = cite.port; var l = Task.Run(() => { using (var c = new ClientLivre(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }
        static BienDuLivre Bien(LivreLu l, string bien) => l.Biens.Single(b => b.Bien == bien);

        // La page ouverte écrit ces lignes, et elles seules, dans leur ordre ; chacune montre ce que le monde en dit, ou le garde à son infobulle.
        static void Juste(PosteDeLaCite poste, IEnumerable<LigneDite> attendues)
        {
            var voulues = attendues.Where(l => !l.EnTete).ToList(); string ou = poste.Volet.OngletMontre.Nom, vues = string.Join(", ", ScenarioChambery.Rangees(poste).Select(x => x.nom)), noms = string.Join(", ", voulues.Select(l => l.Libelle)); if (voulues.Count < 2 || vues != noms) throw Faux("la page « " + ou + " » écrit « " + vues + " » au lieu de « " + noms + " »");
            if (ScenarioChambery.Tait(poste, voulues) is string faute) throw Faux("la page « " + ou + " » : " + faute);
        }

        // Clique une ligne de la page ouverte, et attend que la vue soit arrivée au lieu où elle mène.
        static IEnumerator Mener(CiteDeMontagne cite, PosteDeLaCite poste, string ligne)
        {
            var vue = cite.GetComponent<VilleDeMontagne>().vue.transform; Vector3 la = vue.position, depuis = la; var clic = ScenarioBatirChambery.Presser(poste, ligne, poste.Volet.Cadre); while (clic.MoveNext()) yield return null;
            float pose = Time.realtimeSinceStartup; for (var a = AttentesDeCapture.Jusqua(() => { if (Vector3.Distance(vue.position, la) > 0.02f) { la = vue.position; pose = Time.realtimeSinceStartup; } return Time.realtimeSinceStartup - pose > 0.5f; }, () => "la vue n'arrive nulle part"); a.MoveNext();) yield return null; if (Vector3.Distance(la, depuis) < 1) throw Faux("la ligne « " + ligne + " » ne mène nulle part");
        }

        // Le lieu est au milieu de ce que le volet laisse de l'écran.
        static void Visible(CiteDeMontagne cite, VilleDeMontagne ville, LieuDuLivre l)
        {
            var e = ville.vue.WorldToViewportPoint(new Vector3(l.Ou.x, cite.Sol(l.Ou.x, l.Ou.y), l.Ou.y)); float bord = (Volet.X + Volet.LARGEUR) / 1920; if (e.z <= 0 || e.x < bord + 0.1f || e.x > 0.9f || e.y < 0.25f || e.y > 0.8f) throw Faux("la ligne mène à un lieu qui ne se voit pas : " + e);
        }

        // ---------- La parcelle ----------

        static DevisDeChantier Deviser(CiteDeMontagne cite, int rang) { int port = cite.port; var l = Task.Run(() => { using (var c = new ClientCite(port, TimeSpan.FromSeconds(20))) return c.Deviser(CHAMBERY, SAVOIE, ClientCite.MAISON, rang, MOULIN); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }

        // Un clic sur la parcelle, puis ce qu'on veut y bâtir.
        static IEnumerator Choisir(CiteDeMontagne cite, VilleDeMontagne ville, PosteDeLaCite poste, LotDuSite l, string usage)
        {
            ScenarioBatirChambery.Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null; var clic = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(ScenarioBatirChambery.Sol(cite, l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2)))); while (clic.MoveNext()) yield return null;
            if (poste.Etat.Cible != (ClientCite.MAISON, l.Rang)) throw Faux("le clic sur la parcelle " + l.Rang + " choisit " + poste.Etat.Cible); clic = ScenarioBatirChambery.Presser(poste, usage, poste.Volet.Cadre); while (clic.MoveNext()) yield return null;
        }

        // ---------- Celui qui marche ----------

        static Vector2 Ecran(CiteDeMontagne cite, VilleDeMontagne ville, Personne p) => cite.Rues.Suivre(p.Cle, out _, out var i, out _) && i.dehors ? (Vector2)ville.vue.WorldToScreenPoint((Vector3)i.ou + Vector3.up * cite.Rues.Taille(p) * 0.6f) : throw Faux("celui qu'on suivait est rentré");

        // Cherche d'où le voir en pied, sans mur entre lui et la vue, et y va.
        static IEnumerator Approcher(CiteDeMontagne cite, VilleDeMontagne ville, Personne p)
        {
            const float LOIN = 15; var camera = ville.vue.GetComponent<CameraDeLaCite>(); int caches = 0, hors = 0;
            foreach (int inclinaison in new[] { 14, 22, 32 })
                for (int cap = 0; cap < 360; cap += 20)
                {
                    if (!cite.Rues.Suivre(p.Cle, out _, out var i, out _) || !i.dehors) throw Faux("celui qu'on suivait est rentré"); Vector3 corps = (Vector3)i.ou + Vector3.up * cite.Rues.Taille(p) * 0.6f; var tour = Quaternion.Euler(inclinaison, cap, 0); var oeil = corps - tour * Vector3.forward * LOIN;
                    bool Vue(Vector3 de) { cite.Viser(new Ray(de, (corps - de).normalized), null, out float mur); return mur > Vector3.Distance(de, corps); } if (!Vue(oeil) || !Vue(oeil + tour * Vector3.left * 2) || !Vue(oeil + tour * Vector3.right * 2) || !Vue(oeil + Vector3.up * 1.5f)) { caches++; continue; }
                    camera.Aller(new Vector3(i.ou.x, 0, i.ou.z), cap, inclinaison, LOIN, true); for (int k = 0; k < 3; k++) yield return null; Vector2 e = Ecran(cite, ville, p); var part = new Vector2(e.x / ville.vue.pixelWidth, e.y / ville.vue.pixelHeight); if (!ScenarioBatirChambery.AuJour(part) || ScenarioBatirChambery.Couvert(e)) { hors++; continue; }
                    var rayon = ville.vue.ScreenPointToRay(e); cite.Viser(rayon, null, out float loin); if (cite.Rues.Viser(rayon, loin, 2 * Mathf.Tan(ville.vue.fieldOfView * Mathf.Deg2Rad / 2) / ville.vue.pixelHeight) == p) yield break;
                }
            throw Faux("celui qu'on suit ne se voit de nulle part : " + caches + " angles derrière un mur, " + hors + " sous un panneau");
        }
    }
}
