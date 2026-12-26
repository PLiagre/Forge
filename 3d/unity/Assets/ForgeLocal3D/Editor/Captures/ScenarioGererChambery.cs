using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace ForgeLocal3D.Captures
{
    // Gérer Chambéry, à la souris et contre le vrai service. La souris d'épreuve est celle de `chambery-batir`.
    //   1-livre      « Le livre » ouvert à la page de la halle : le pain manque faute de farine, et la farine faute de moulins ; un clic sur
    //                la ligne de la farine mène au moulin ;
    //   2-consigne   « Les consignes » : les meuniers d'abord, et les syndics n'ouvrent plus d'atelier ; au jour suivant le moulin a des
    //                bras de plus, et il fait plus de farine ;
    //   3-devis      « Construire », un clic sur une parcelle de la berge, « Moulin » : ce qu'il ferait à cette place, avant de le bâtir ;
    //   4-meunier    « Bâtir » : le moulin se lève, un foyer de meuniers y loge ; le meunier porte sa farine à la halle et revient au moulin
    //                avec du grain, et un clic sur lui le dit ;
    //   5-farine     le livre : « Meuniers » mène au nouveau moulin, « Farine » à la halle, où la sienne est arrivée ; tous les fours cuisent, plus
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
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => poste.Livre != null && !poste.Voilee, () => "le livre n'est pas là"); a.MoveNext();) yield return null;

            // Page après page, ce qui s'écrit est ce que le monde dit aujourd'hui.
            e = ScenarioBatirChambery.Presser(poste, "Le livre (L)"); while (e.MoveNext()) yield return null; e = AJour(poste); while (e.MoveNext()) yield return null; depart = Lu(cite);
            foreach (string page in new[] { LivreDeLaCite.METIERS, LivreDeLaCite.GRAIN, LivreDeLaCite.HALLE })
            {
                e = ScenarioBatirChambery.Presser(poste, page); while (e.MoveNext()) yield return null; if (poste.Livre.Page != page) throw Faux("la page « " + page + " » ne s'ouvre pas");
                var attendues = page == LivreDeLaCite.METIERS ? MotsDuLivre.DesMetiers(depart) : page == LivreDeLaCite.GRAIN ? MotsDuLivre.DuGrain(depart) : MotsDuLivre.DeLaHalle(depart); string dit = Ecrit(Page(poste).Lignes), voulu = Ecrit(attendues.ConvertAll(l => l.Ligne)); if (dit != voulu || attendues.Count < 5) throw Faux("la page « " + page + " » dit « " + dit + " » au lieu de « " + voulu + " »");
                if (TexteDuMonde.Interdit(poste.Livre.Texte) != null || TexteDuMonde.SansUnite(poste.Livre.Texte) != null) throw Faux("la page « " + page + " » est mal écrite : " + poste.Livre.Texte);
            }
            foreach (string bien in new[] { PAIN, FARINE }) if (Bien(depart, bien).Cause?.Usage != MOULIN) throw Faux("le moulin n'est pas ce qui manque pour « " + bien + " » : l'épreuve n'a rien à montrer"); if (depart.Bras.Any(b => b.Renfort > 0)) throw Faux("la ville prête déjà la main");

            // La ligne de la farine mène au moulin : il se voit, à côté du livre, entouré.
            e = Mener(cite, poste, "bien:" + FARINE); while (e.MoveNext()) yield return null; var ou = Bien(depart, FARINE).Cause.Lieux[0]; var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; Visible(cite, ville, ou);
            Debug.Log("CAPTURE chambery-gerer : jour " + depart.Tick + ", « " + Ecrit(Page(poste).Lignes.Where(l => l.Cle == "bien:" + FARINE)) + " » mène à « " + ou.Nom + " »"); yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "2-consigne", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Consigne(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var avant = ScenarioGensDeChambery.Lus(cite).Ateliers.Single(a => a.Usage == MOULIN);
            string meuniers = depart.DAbord.Choix.Single(c => c.valeur == MOULIN).nom, ateliers = depart.Syndics.Choix.Single(c => c.valeur == "ateliers").nom; if (!depart.Syndics.Valeur.Contains("ateliers")) throw Faux("les syndics n'ouvrent déjà plus d'atelier");
            foreach (string bouton in new[] { LivreDeLaCite.CONSIGNES, meuniers, ateliers }) { var e = ScenarioBatirChambery.Presser(poste, bouton); while (e.MoveNext()) yield return null; }
            var o = AJour(poste); while (o.MoveNext()) yield return null; var demain = Lu(cite); if (demain.DAbord.Demain != MOULIN || demain.Syndics.Demain?.Contains("ateliers") != false || demain.Syndics.Demain.Count != depart.Syndics.Valeur.Count - 1) throw Faux("le monde n'a pas reçu les consignes : « " + demain.DAbord.Demain + " », " + string.Join(", ", demain.Syndics.Demain ?? new List<string> { "rien" }));
            if (!poste.Livre.Texte.Contains("Votre consigne vaudra au jour suivant.")) throw Faux("le livre ne dit pas quand la consigne vaudra : " + poste.Livre.Texte);

            // Au jour suivant, la ville la suit : des paysans prêtent la main au moulin, et il fait plus de farine.
            o = ScenarioBatirChambery.Jouer(cite.port, 1); while (o.MoveNext()) yield return null; o = ScenarioBatirChambery.Suivre(cite); while (o.MoveNext()) yield return null; o = AJour(poste); while (o.MoveNext()) yield return null; var l = Lu(cite); var apres = ScenarioGensDeChambery.Lus(cite).Ateliers.Single(a => a.Usage == MOULIN);
            if (l.DAbord.Valeur != MOULIN || l.DAbord.Demain != null || l.Syndics.Valeur.Contains("ateliers")) throw Faux("la ville ne suit pas la consigne"); if (apres.Renfort < 1 || !(apres.FaitKg > avant.FaitKg * 1.2)) throw Faux("la consigne ne change rien au moulin : " + avant.FaitKg + " puis " + apres.FaitKg + " kg par jour, " + apres.Renfort + " foyers prêtés");
            if (Bien(l, PAIN).Couverture <= Bien(depart, PAIN).Couverture) throw Faux("le pain n'y gagne rien"); if (TexteDuMonde.Interdit(poste.Livre.Texte) != null || TexteDuMonde.SansUnite(poste.Livre.Texte) != null) throw Faux("la page des consignes est mal écrite : " + poste.Livre.Texte);
            Debug.Log("CAPTURE chambery-gerer : jour " + l.Tick + ", « " + meuniers + " » d'abord : " + avant.FaitKg.ToString("0") + " puis " + apres.FaitKg.ToString("0") + " kg de farine par jour, du pain pour " + Bien(depart, PAIN).Couverture.ToString("P0") + " puis " + Bien(l, PAIN).Couverture.ToString("P0") + " des habitants");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "3-devis", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Devis(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; string usage = cite.Etat.Usages[MOULIN];
            foreach (string bouton in new[] { "Le livre (L)", "Construire (B)" }) { var b = ScenarioBatirChambery.Presser(poste, bouton); while (b.MoveNext()) yield return null; } if (poste.Livre.Ouvert || !poste.Construit) throw Faux("le livre reste ouvert, ou le mode construction ne s'ouvre pas");

            // Loin de la rivière, le monde refuse le moulin et dit pourquoi ; sur la berge, le feuillet dit ce qu'il y ferait. Une ruine n'est pas une parcelle nue.
            var libres = cite.Site.Lots.Where(l => cite.Libre(l) && cite.RuineSur(l.Rang) == null).ToList(); var possibles = libres.Select(x => (x, d: Deviser(cite, x.Rang))).ToList(); var refuse = possibles.First(p => p.d.Refus != null && p.x.Quartier == "bourg"); var berge = possibles.Where(p => p.d.Refus == null).OrderByDescending(p => p.d.Atelier.UtileKgParJour).First(); lot = berge.x.Rang; prevu = berge.d.Atelier;
            var e = Choisir(cite, ville, poste, refuse.x, usage); while (e.MoveNext()) yield return null; string refus = FeuilletDesTravaux.DireLeDevis(refuse.d); for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux.Texte.Contains(refus) && !poste.Travaux.Pret, () => "le feuillet ne dit pas pourquoi le moulin ne peut pas se bâtir là : « " + poste.Travaux.Texte + " » au lieu de « " + refus + " »"); a.MoveNext();) yield return null;
            e = Choisir(cite, ville, poste, berge.x, usage); while (e.MoveNext()) yield return null; string dit = FeuilletDesTravaux.DireLeDevis(berge.d); for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux.Texte.Contains(dit) && poste.Travaux.Pret, () => "le feuillet ne dit pas ce que le moulin ferait : « " + poste.Travaux.Texte + " » au lieu de « " + dit + " »"); a.MoveNext();) yield return null;
            string ouvrage = MotsDuLivre.Peser(prevu.KgParJour) + " de farine par jour"; if (!dit.Contains(ouvrage) || TexteDuMonde.Interdit(poste.Travaux.Texte) != null || TexteDuMonde.SansUnite(poste.Travaux.Texte) != null) throw Faux("le devis est mal écrit : " + poste.Travaux.Texte);
            Debug.Log("CAPTURE chambery-gerer : " + possibles.Count(p => p.d.Refus == null) + " parcelles libres au bord de l'eau sur " + libres.Count + " ; lot " + refuse.x.Rang + " : « " + refus + " » ; lot " + lot + " : « " + dit.Replace("\n", " / ") + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "4-meunier", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Meunier(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (lot < 0) throw Faux("aucune parcelle n'a été choisie"); yield return null;
            var e = ScenarioBatirChambery.Commander(cite, poste, FeuilletDesTravaux.BATIR); while (e.MoveNext()) yield return null; if (!ScenarioBatirChambery.Lue(cite).Promis.Contains((ClientCite.MAISON, lot))) throw Faux("le monde n'a pas reçu l'ordre");
            for (int j = 0; j < 40 && cite.MaisonSur(lot) == null; j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; }
            if (cite.MaisonSur(lot)?.Usage != MOULIN) throw Faux("le moulin ne se bâtit pas"); e = ScenarioBatirChambery.Presser(poste, "Construire (B)"); while (e.MoveNext()) yield return null; poste.Travaux.Viser(null);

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
            string bonne = "\nMoulin : " + TexteDuMonde.Nombre(lui.Bras) + " bras au travail hier, " + MotsDuLivre.Peser(lui.FaitKg) + " de farine.\n"; for (var a = AttentesDeCapture.Jusqua(() => poste.Habitants.Passant == meunier.Cle && poste.Habitants.Texte.Contains(bonne), () => "le clic sur le meunier ne dit pas « " + bonne.Trim() + " » : « " + poste.Habitants.Texte + " »"); a.MoveNext();) yield return null;
            string dit = poste.Habitants.Texte; if (!dit.StartsWith("Meunier\nPorte la farine à la halle", StringComparison.Ordinal) || TexteDuMonde.Interdit(dit) != null || TexteDuMonde.SansUnite(dit) != null) throw Faux("le feuillet du meunier dit « " + dit + " »");
            Debug.Log("CAPTURE chambery-gerer : jour " + m.Tick + ", moulin du lot " + lot + ", " + lui.Foyers + " foyers dont " + lui.Renfort + " prêtés, " + lui.FaitKg.ToString("0") + " kg par jour, " + voyages + " voyages du meunier à la halle, " + venus.Count + " paysans venus d'ailleurs ; « " + dit.Replace("\n", " / ") + " »");
            rues.Arretee = true; var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gerer", "5-farine", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Farine(Camera camera)
        {
            const int DEUX_SEMAINES = 14; var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); cite.Rues.Arretee = false; yield return null;
            var e = ScenarioBatirChambery.Jouer(cite.port, DEUX_SEMAINES); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; foreach (string bouton in new[] { "Le livre (L)", LivreDeLaCite.METIERS }) { e = ScenarioBatirChambery.Presser(poste, bouton); while (e.MoveNext()) yield return null; } e = AJour(poste); while (e.MoveNext()) yield return null;

            // Clic après clic, la ligne des meuniers mène d'un moulin à l'autre : au nouveau aussi.
            var l = Lu(cite); var meuniers = l.Bras.Single(b => b.Usage == MOULIN); int rang = meuniers.Lieux.FindIndex(x => x.Lot == lot); if (rang < 0) throw Faux("le livre ne mène pas au nouveau moulin"); for (int n = 0; n <= rang; n++) { e = Mener(cite, poste, "metier:" + meuniers.Metier); while (e.MoveNext()) yield return null; } Visible(cite, ville, meuniers.Lieux[rang]);
            e = ScenarioBatirChambery.Presser(poste, LivreDeLaCite.HALLE); while (e.MoveNext()) yield return null; var farine = Bien(l, FARINE); if (Ecrit(Page(poste).Lignes) != Ecrit(MotsDuLivre.DeLaHalle(l).ConvertAll(x => x.Ligne))) throw Faux("la halle n'est pas celle du jour");
            if (farine.Cause != null || farine.StockKg <= 0 || !(farine.EntreKg > Bien(depart, FARINE).EntreKg * 1.2)) throw Faux("la farine n'arrive pas à la halle : " + Bien(depart, FARINE).EntreKg + " puis " + farine.EntreKg + " kg entrés, " + farine.StockKg + " kg en halle");
            var fours = l.Bras.Single(b => b.Usage == "four"); var alors = depart.Bras.Single(b => b.Usage == "four"); if (fours.Ouverts != fours.Ateliers || alors.Ouverts >= fours.Ouverts || !(Bien(l, PAIN).Couverture > Bien(depart, PAIN).Couverture * 1.5)) throw Faux(alors.Ouverts + " puis " + fours.Ouverts + " fours ouverts sur " + fours.Ateliers + ", du pain pour " + Bien(depart, PAIN).Couverture + " puis " + Bien(l, PAIN).Couverture);

            // Elle ne manque plus : sa ligne mène à la halle, où elle attend le four.
            e = Mener(cite, poste, "bien:" + FARINE); while (e.MoveNext()) yield return null; var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; Visible(cite, ville, farine.Lieux[0]);
            if (TexteDuMonde.Interdit(poste.Livre.Texte) != null || TexteDuMonde.SansUnite(poste.Livre.Texte) != null) throw Faux("la page de la halle est mal écrite : " + poste.Livre.Texte);
            Debug.Log("CAPTURE chambery-gerer : jour " + l.Tick + ", " + farine.EntreKg.ToString("0") + " kg de farine entrés en " + l.Jours + " jours, " + farine.StockKg.ToString("0") + " kg en halle ; " + alors.Ouverts + " puis " + fours.Ouverts + " fours ouverts, du pain pour " + Bien(depart, PAIN).Couverture.ToString("P0") + " puis " + Bien(l, PAIN).Couverture.ToString("P0") + " des habitants"); yield return ville.vue;
        }

        // ---------- Le livre ----------

        static LivreLu Lu(CiteDeMontagne cite) { int port = cite.port; var l = Task.Run(() => { using (var c = new ClientLivre(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }
        static BienDuLivre Bien(LivreLu l, string bien) => l.Biens.Single(b => b.Bien == bien);
        static PageDeRegistre Page(PosteDeLaCite poste) => poste.Toile.GetComponentsInChildren<PageDeRegistre>().Single();
        static string Ecrit(IEnumerable<LigneDeRegistre> lignes) => string.Join(" / ", lignes.Select(l => string.Join(" ", new[] { l.Libelle }.Concat(l.Mesures).Append(l.Note).Append(l.Faute).Where(t => !string.IsNullOrEmpty(t)))));
        static IEnumerator AJour(PosteDeLaCite poste) { for (var a = AttentesDeCapture.Jusqua(() => { if (poste.Livre.Absence != null) throw Faux(poste.Livre.Absence); return poste.Livre.AJour; }, () => poste.Livre.Ouvert ? "le livre est au jour " + poste.Livre.Lu?.Tick + ", la ville au jour " + poste.GetComponent<CiteDeMontagne>().Etat.Tick : "le livre est fermé"); a.MoveNext();) yield return null; }

        // Clique une ligne du livre, et attend que la vue soit arrivée au lieu où elle mène.
        static IEnumerator Mener(CiteDeMontagne cite, PosteDeLaCite poste, string cle)
        {
            Canvas.ForceUpdateCanvases(); var ou = Page(poste).Milieu(cle) ?? throw Faux("la ligne « " + cle + " » ne se voit pas"); var clic = ScenarioBatirChambery.Cliquer(ou); while (clic.MoveNext()) yield return null; if (Page(poste).Suivie != cle) throw Faux("le clic sur la ligne « " + cle + " » suit « " + Page(poste).Suivie + " »");
            var vue = cite.GetComponent<VilleDeMontagne>().vue.transform; Vector3 la = vue.position; float pose = Time.realtimeSinceStartup; for (var a = AttentesDeCapture.Jusqua(() => { if (Vector3.Distance(vue.position, la) > 0.02f) { la = vue.position; pose = Time.realtimeSinceStartup; } return Time.realtimeSinceStartup - pose > 0.5f; }, () => "la vue n'arrive nulle part"); a.MoveNext();) yield return null;
        }

        // Le lieu est au milieu de ce que le livre laisse de l'écran.
        static void Visible(CiteDeMontagne cite, VilleDeMontagne ville, LieuDuLivre l)
        {
            var e = ville.vue.WorldToViewportPoint(new Vector3(l.Ou.x, cite.Sol(l.Ou.x, l.Ou.y), l.Ou.y)); float bord = (LivreDeLaCite.LARGEUR + 24) / 1920; if (e.z <= 0 || e.x < bord + 0.1f || e.x > 0.9f || e.y < 0.25f || e.y > 0.8f) throw Faux("la ligne mène à un lieu qui ne se voit pas : " + e);
        }

        // ---------- La parcelle ----------

        static DevisDeChantier Deviser(CiteDeMontagne cite, int rang) { int port = cite.port; var l = Task.Run(() => { using (var c = new ClientCite(port, TimeSpan.FromSeconds(20))) return c.Deviser(CHAMBERY, SAVOIE, ClientCite.MAISON, rang, MOULIN); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }

        // Un clic sur la parcelle, puis ce qu'on veut y bâtir.
        static IEnumerator Choisir(CiteDeMontagne cite, VilleDeMontagne ville, PosteDeLaCite poste, LotDuSite l, string usage)
        {
            ScenarioBatirChambery.Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null; var clic = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(ScenarioBatirChambery.Sol(cite, l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2)))); while (clic.MoveNext()) yield return null;
            if (poste.Travaux.Cible != (ClientCite.MAISON, l.Rang)) throw Faux("le clic sur la parcelle " + l.Rang + " choisit " + poste.Travaux.Cible); clic = ScenarioBatirChambery.Presser(poste, usage); while (clic.MoveNext()) yield return null;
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
                    camera.Aller(new Vector3(i.ou.x, 0, i.ou.z), cap, inclinaison, LOIN, true); for (int k = 0; k < 3; k++) yield return null; Vector2 e = Ecran(cite, ville, p); var part = new Vector2(e.x / ville.vue.pixelWidth, e.y / ville.vue.pixelHeight); if (part.x < 0.34f || part.x > 0.97f || part.y < 0.26f || part.y > 0.96f) { hors++; continue; } // sous un feuillet
                    var rayon = ville.vue.ScreenPointToRay(e); cite.Viser(rayon, null, out float loin); if (cite.Rues.Viser(rayon, loin, 2 * Mathf.Tan(ville.vue.fieldOfView * Mathf.Deg2Rad / 2) / ville.vue.pixelHeight) == p) yield break;
                }
            throw Faux("celui qu'on suit ne se voit de nulle part : " + caches + " angles derrière un mur, " + hors + " sous un feuillet");
        }
    }
}
