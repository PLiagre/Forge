using System;
using System.Collections;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;

namespace ForgeLocal3D.Captures
{
    // Le plan de Chambéry, à la souris et contre le vrai service. La souris d'épreuve est celle de `chambery-batir`.
    //   1-avis       le feu que le monde vient d'allumer se dit au bas de l'écran ; « Voir » mène à la maison et l'entoure ;
    //   2-eau        la croix range l'avis. « Le plan » : chaque maison a la couleur du mot de son puits, compté comme le monde le compte ; un clic
    //                sur l'une d'elles dit le sien ;
    //   3-puits      « Construire », une parcelle libre, « Puits » : qui y boirait, et ce que toute la ville y gagnerait ;
    //   4-creuse     « Creuser » : le puits se creuse, ses voisins y boivent, et le plan promet moins de morts ;
    //   5-ruine      la maison qui a brûlé : un clic dit depuis quand, ce que vaut sa place, et ce qu'il faut pour la relever.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve du monde, et échoue sinon.
    static class ScenarioPlanDeChambery
    {
        const string SAVOIE = "grande-12", LE_PLAN = "Le plan (V)", CONSTRUIRE = "Construire (B)"; const long CHAMBERY = 10433;
        const int AVANT = 10; // les jours qu'il faut au grenier pour payer un chantier
        static int lot = -1; static QuartiersLus depart; static DevisDeChantier promis;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery-plan : " + raison);

        [ScenarioDeCapture("chambery-plan", "1-avis", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Avis(Camera camera)
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; // une épreuve sans fenêtre n'a jamais le focus
            GestesDeCapture.Deposer(PanneauLieu.DEFAULT_SERVICE_PORT, "{\"type\":\"choisir_depart\",\"maison\":\"" + SAVOIE + "\"}"); var e = ScenarioBatirChambery.Jouer(PanneauLieu.DEFAULT_SERVICE_PORT, AVANT); while (e.MoveNext()) yield return null;
            SceneManager.LoadScene(CiteDeMontagne.SCENE); yield return null; e = ScenarioChambery.Dressee(); while (e.MoveNext()) yield return null;
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => poste.Vues != null && !poste.Voilee, () => "la cité n'a pas ses feuillets"); a.MoveNext();) yield return null;

            // L'avis est celui que le monde sert, avec sa rue et son compte ; la bande tient à l'écran, et son bouton mène à ce qu'elle dit.
            var servi = ScenarioBatirChambery.Lue(cite).Avis.FirstOrDefault(a => a.Sorte == ClientQuartiers.FEU) ?? throw Faux("aucun feu ne vient de prendre : l'épreuve n'a rien à montrer"); string dit = MotsDuPlan.Prevenir(servi); Propre(dit); for (var a = AttentesDeCapture.Jusqua(() => poste.Avis.Texte == dit, () => "l'avis dit « " + poste.Avis.Texte + " » au lieu de « " + dit + " »"); a.MoveNext();) yield return null;
            var avant = ville.vue.transform.position; e = ScenarioBatirChambery.Presser(poste, AvisDeLaCite.VOIR); while (e.MoveNext()) yield return null; for (var a = AttentesDeCapture.Jusqua(() => (ville.vue.transform.position - avant).magnitude > 1, () => "« Voir » ne mène nulle part"); a.MoveNext();) yield return null;
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; foreach (int brule in servi.Lots) { var l = cite.Site.Lots[brule]; var ou = ville.vue.WorldToViewportPoint(ScenarioBatirChambery.Sol(cite, l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2))); if (ou.z <= 0 || ou.x < 0.3f || ou.x > 0.95f || ou.y < 0.25f || ou.y > 0.9f) throw Faux("« Voir » mène à côté du lot " + brule + " : " + ou); var montre = cite.Viser(ville.vue.ViewportPointToRay(ou), null); if (montre != (ClientCite.MAISON, brule)) throw Faux("devant la maison brûlée du lot " + brule + ", on voit " + montre); }
            if (poste.Avis.Texte != dit) throw Faux("l'avis s'efface avant d'être rangé"); Debug.Log("CAPTURE chambery-plan : jour " + cite.Etat.Tick + ", « " + dit + " », lots " + string.Join(", ", servi.Lots)); yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "2-eau", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Eau(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; Canvas.ForceUpdateCanvases(); string avis = poste.Avis.Texte; var e = ScenarioBatirChambery.Cliquer(poste.Avis.Ranger.transform.position + new Vector3(8, -8)); while (e.MoveNext()) yield return null; if (avis == "" || poste.Avis.Texte == avis) throw Faux("la croix ne range pas l'avis « " + avis + " »");
            e = ScenarioBatirChambery.Presser(poste, LE_PLAN); while (e.MoveNext()) yield return null; e = AJour(cite, poste); while (e.MoveNext()) yield return null; depart = Lus(cite); Juste(poste, depart); if (poste.Vues.Vue != ClientQuartiers.EAU) throw Faux("le plan ne s'ouvre pas sur l'eau");

            // Un clic sur une maison dont l'eau est la pire : son mot est celui du monde.
            int k = Rang(depart, ClientQuartiers.EAU); var elle = depart.Maisons.Values.Where(m => m.Classes[k] == ClientQuartiers.MOTS - 1 && cite.MaisonSur(m.Lot) != null).OrderBy(m => m.Lot).FirstOrDefault() ?? throw Faux("aucune eau n'est infecte : l'épreuve n'a rien à montrer");
            ScenarioBatirChambery.Viser(cite, ville, cite.Site.Lots[elle.Lot]); for (int i = 0; i < 4; i++) yield return null; var b = cite.Maisons[elle.Lot]; var emprise = b.maison.emprise; var toit = b.objet.transform.TransformPoint(new Vector3((emprise.x + emprise.z) / 2, (b.maison.hauteurDuMur + b.maison.hauteurDuFaite) / 2, (emprise.y + emprise.w) / 2));
            e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(toit)); while (e.MoveNext()) yield return null; string mot = depart.Vues[k].Mots[elle.Classes[k]].ToLowerInvariant(); for (var a = AttentesDeCapture.Jusqua(() => poste.Vues.Maison == elle.Lot && poste.Vues.Texte.Contains(mot), () => "le clic sur la maison " + elle.Lot + " ne dit pas « " + mot + " » : " + poste.Vues.Texte); a.MoveNext();) yield return null;
            poste.Habitants.Fermer(); ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(50, 0, 0), 8, 34, 390, true); for (int i = 0; i < 4; i++) yield return null;
            foreach (string eau in depart.Points.Where(p => p.Classe == ClientQuartiers.MOTS - 1).Select(p => p.Nom)) if (!poste.Vues.Etiquettes.Any(t => t.StartsWith(eau, StringComparison.Ordinal))) throw Faux("« " + eau + " » n'a pas son étiquette : " + string.Join(" | ", poste.Vues.Etiquettes));
            Debug.Log("CAPTURE chambery-plan : jour " + depart.Tick + ", « " + poste.Vues.Texte.Replace("\n", " / ") + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "3-puits", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Puits(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var e = ScenarioBatirChambery.Presser(poste, CONSTRUIRE); while (e.MoveNext()) yield return null; if (!poste.Construit) throw Faux("le mode construction ne s'ouvre pas");
            var libres = cite.Site.Lots.Where(l => l.Quartier == "bourg" && cite.Libre(l) && cite.RuineSur(l.Rang) == null).ToList(); var devis = libres.Where((_, i) => i % 4 == 0).Select(l => (l, d: Deviser(cite, l.Rang))).Where(x => x.d.Refus == null).ToList(); if (devis.Count == 0) throw Faux("le monde refuse un puits sur les " + libres.Count + " parcelles libres du bourg");
            LotDuSite place; (place, promis) = devis.OrderBy(x => x.d.Endroit.Apres.Morts - x.d.Endroit.Avant.Morts).First(); lot = place.Rang; if (promis.Endroit.Apres.Morts > promis.Endroit.Avant.Morts - 1) throw Faux("aucun puits n'épargnerait personne");

            // Un clic sur la parcelle, « Puits » : le volet dit ce que le monde répond de cette place-là.
            ScenarioBatirChambery.Viser(cite, ville, place); for (int i = 0; i < 4; i++) yield return null; e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(ScenarioBatirChambery.Sol(cite, place.A + place.Vers * (place.Largeur / 2) + place.VersLeFond * (place.Profondeur / 2)))); while (e.MoveNext()) yield return null;
            if (poste.Travaux.Cible != (ClientCite.MAISON, lot)) throw Faux("le clic sur la parcelle " + lot + " choisit " + poste.Travaux.Cible); e = ScenarioBatirChambery.Presser(poste, cite.Etat.Usages[ClientCite.PUITS]); while (e.MoveNext()) yield return null;
            string dit = MotsDuPlan.DireLEndroit(promis.Endroit); for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux.Place.Texte.Contains(dit), () => "le volet ne dit pas « " + dit + " » : « " + poste.Travaux.Place.Texte + " »"); a.MoveNext();) yield return null; Propre(poste.Travaux.Texte);
            Debug.Log("CAPTURE chambery-plan : lot " + lot + " sur " + devis.Count + " places, « " + dit.Replace("\n", " / ") + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "4-creuse", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Creuse(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (lot < 0) throw Faux("aucune parcelle n'a été choisie"); yield return null;
            var e = ScenarioBatirChambery.Commander(cite, poste, FeuilletDesTravaux.CREUSER); while (e.MoveNext()) yield return null; for (int j = 0; j < 40 && !cite.Etat.Puits.Contains(lot); j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; }
            if (!cite.Etat.Puits.Contains(lot)) throw Faux("le puits ne se creuse pas"); e = ScenarioBatirChambery.Presser(poste, CONSTRUIRE); while (e.MoveNext()) yield return null; poste.Travaux.Viser(null); e = AJour(cite, poste); while (e.MoveNext()) yield return null;

            // Ce que le devis promettait est là : ses voisins y boivent, et le plan promet moins de morts.
            var l = Lus(cite); Juste(poste, l); var neuf = l.Points.SingleOrDefault(p => p.Lot == lot) ?? throw Faux("le plan ne connaît pas le nouveau puits"); var dit = promis.Endroit.Points.Single(p => p.Lot == lot);
            if (Math.Abs(neuf.Habitants - dit.Habitants) > dit.Habitants * 0.05) throw Faux("le devis promettait " + dit.Habitants + " habitants au puits, ils sont " + neuf.Habitants); if (!(l.Attendu.Morts < depart.Attendu.Morts - 1)) throw Faux("le puits n'épargne personne : " + depart.Attendu.Morts + " puis " + l.Attendu.Morts + " morts promis");
            var ou = cite.Site.Lots[lot]; ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(ou.A.x, 0, ou.A.y), 8, 32, 130, true); for (int i = 0; i < 4; i++) yield return null; if (!poste.Vues.Etiquettes.Any(t => t.StartsWith(neuf.Nom, StringComparison.Ordinal))) throw Faux("le nouveau puits n'a pas son étiquette");
            Debug.Log("CAPTURE chambery-plan : jour " + l.Tick + ", « " + neuf.Nom + " » au lot " + lot + ", " + neuf.Mot + ", " + neuf.Habitants + " habitants ; " + depart.Attendu.Morts.ToString("0") + " puis " + l.Attendu.Morts.ToString("0") + " morts promis en " + l.Ans + " ans"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "5-ruine", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Ruine(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var e = ScenarioBatirChambery.Presser(poste, LE_PLAN); while (e.MoveNext()) yield return null; if (poste.Vues.Ouvert) throw Faux("le plan reste ouvert");
            var brulee = cite.Etat.Ruines.FirstOrDefault() ?? throw Faux("aucune maison n'a brûlé : l'épreuve n'a rien à montrer"); if (cite.MaisonSur(brulee.Lot) != null || cite.RuineSur(brulee.Lot) == null) throw Faux("la maison brûlée du lot " + brulee.Lot + " est encore debout"); var l = cite.Site.Lots[brulee.Lot]; var m = l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * 3;

            // On cherche d'où la voir : le clic doit tomber sur elle, pas sur la maison d'en face.
            var oeil = ville.vue.GetComponent<CameraDeLaCite>(); var sol = ScenarioBatirChambery.Sol(cite, m); bool vue = false;
            foreach (int penche in new[] { 44, 56, 70 }) for (int cap = 0; cap < 360 && !vue; cap += 30) { oeil.Aller(new Vector3(m.x, 0, m.y), cap, penche, 34, true); for (int i = 0; i < 3; i++) yield return null; var de = ville.vue.transform.position; vue = cite.Viser(new Ray(de, (sol - de).normalized), sol) == (ClientCite.MAISON, brulee.Lot); }
            if (!vue) throw Faux("la ruine ne se voit de nulle part");
            e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(sol)); while (e.MoveNext()) yield return null; if (poste.Travaux.Cible != (ClientCite.MAISON, brulee.Lot)) throw Faux("le clic sur la ruine " + brulee.Lot + " choisit " + poste.Travaux.Cible);
            string depuis = "Maison brûlée il y a " + TexteDuMonde.Jours(brulee.IlYAJours); for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux.Texte.Contains(depuis) && poste.Travaux.Place.Montre && poste.Travaux.Pret, () => "le feuillet ne dit pas « " + depuis + " » : " + poste.Travaux.Texte); a.MoveNext();) yield return null;
            if (poste.Travaux.Ordonner.GetComponentInChildren<UnityEngine.UI.Text>().text != FeuilletDesTravaux.RELEVER) throw Faux("une ruine ne s'offre pas à relever"); Propre(poste.Travaux.Texte);
            Debug.Log("CAPTURE chambery-plan : jour " + cite.Etat.Tick + ", ruine du lot " + brulee.Lot + ", « " + poste.Travaux.Texte.Replace("\n", " / ") + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        // ---------- Le plan ----------

        static T Lire<T>(Func<Lecture<T>> quoi) where T : class { var l = Task.Run(quoi).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }
        static QuartiersLus Lus(CiteDeMontagne cite) { int port = cite.port; return Lire(() => { using (var c = new ClientQuartiers(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }); }
        static DevisDeChantier Deviser(CiteDeMontagne cite, int rang) { int port = cite.port; return Lire(() => { using (var c = new ClientCite(port, TimeSpan.FromSeconds(20))) return c.Deviser(CHAMBERY, SAVOIE, ClientCite.MAISON, rang, ClientCite.PUITS); }); }
        static int Rang(QuartiersLus l, string vue) => l.Vues.FindIndex(v => v.Vue == vue);
        static void Propre(string dit) { if (TexteDuMonde.Interdit(dit) != null || TexteDuMonde.SansUnite(dit) != null) throw Faux("mal écrit : " + dit); }
        static IEnumerator AJour(CiteDeMontagne cite, PosteDeLaCite poste) { for (var a = AttentesDeCapture.Jusqua(() => { if (poste.Vues.Absence != null) throw Faux(poste.Vues.Absence); return poste.Vues.AJour; }, () => "le plan est au jour " + poste.Vues.Lus?.Tick + ", la ville au jour " + cite.Etat.Tick); a.MoveNext();) yield return null; }

        // La légende compte les maisons comme le monde, et dit ce que le plan promet.
        static void Juste(PosteDeLaCite poste, QuartiersLus l)
        {
            int k = Rang(l, poste.Vues.Vue); string dit = poste.Vues.Texte; Propre(dit); if (!dit.Contains(MotsDuPlan.Promettre(l.Attendu, l.Ans))) throw Faux("le plan ne dit pas ce qu'il promet : " + dit);
            for (int c = 0; c < ClientQuartiers.MOTS; c++) { string compte = l.Vues[k].Mots[c] + "\n" + MotsDuLivre.Compter(l.Maisons.Values.Count(m => m.Classes[k] == c), "maison", "maisons"); if (!dit.Contains(compte)) throw Faux("la légende ne dit pas « " + compte.Replace("\n", " : ") + " » : " + dit); }
        }
    }
}
