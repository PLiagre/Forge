using System;
using System.Collections;
using System.Linq;
using System.Threading.Tasks;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;

namespace ForgeLocal3D.Captures
{
    // Les gens de Chambéry, à la souris et contre le vrai service. La souris d'épreuve est celle de `chambery-batir`.
    //   1-rue        la ville au milieu du jour : cinq cents personnes dehors, et à chaque atelier les bras que le monde lui donne ;
    //   2-passant    un clic sur un forgeron à son enclume : son métier, son logis, ce que sa forge a fait hier, ce qu'il mange ;
    //   3-maison     un clic sur sa maison : tous ses foyers, et ceux qu'on voit dehors ;
    //   4-chantier   une maison qui monte a les ouvriers que le monde y paie, et un clic sur l'un d'eux le dit.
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
            e = ScenarioBatirChambery.Cliquer(ecran); while (e.MoveNext()) yield return null; for (var a = AttentesDeCapture.Jusqua(() => poste.Habitants.Passant != null && poste.Habitants.Texte.Length > 40, () => "le clic sur le forgeron n'ouvre aucun feuillet"); a.MoveNext();) yield return null;
            if (poste.Habitants.Passant != forgeron) throw Faux("le clic choisit un autre que lui : " + poste.Habitants.Texte); var m = Lus(cite); var forge = m.Ateliers.Single(q => q.Lot == maison); string dit = poste.Habitants.Texte;
            foreach (string mot in new[] { "Forgeron\n", "\nVit ", "\nForge : " + forge.Bras + " bras au travail hier, ", "On mange à sa faim : " + TexteDuMonde.Masse(m.Vivres.RationKg) + " de grain par tête et par jour." }) if (!dit.Contains(mot)) throw Faux("le feuillet ne dit pas « " + mot.Trim() + " » : " + dit);
            if (!forge.Ouvert || TexteDuMonde.Interdit(dit) != null || TexteDuMonde.SansUnite(dit) != null) throw Faux("le feuillet est mal écrit : " + dit); Debug.Log("CAPTURE chambery-gens : « " + dit.Replace("\n", " / ") + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "3-maison", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Maison(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (maison < 0) throw Faux("aucun forgeron n'a été choisi"); poste.Habitants.Fermer(); yield return null;
            var b = cite.Maisons[maison]; var l = cite.Site.Lots[maison]; ScenarioBatirChambery.Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null; var emprise = b.maison.emprise; var toit = b.objet.transform.TransformPoint(new Vector3((emprise.x + emprise.z) / 2, (b.maison.hauteurDuMur + b.maison.hauteurDuFaite) / 2, (emprise.y + emprise.w) / 2));
            var e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(toit)); while (e.MoveNext()) yield return null; if (poste.Habitants.Maison != maison || poste.Travaux.Cible != (ClientCite.MAISON, maison)) throw Faux("le clic sur la maison " + maison + " choisit " + poste.Travaux.Cible);
            var m = Lus(cite); var servie = m.Logis.Single(q => q.Lot == maison); var forge = m.Ateliers.Single(q => q.Lot == maison); string foyers = servie.Foyers + (servie.Foyers > 1 ? " foyers, " : " foyer, ") + servie.Foyers * 5 + " habitants"; for (var a = AttentesDeCapture.Jusqua(() => poste.Habitants.Texte.Contains(foyers), () => "le feuillet ne dit pas « " + foyers + " » : " + poste.Habitants.Texte); a.MoveNext();) yield return null;
            string dit = poste.Habitants.Texte; foreach (string mot in new[] { cite.Etat.Niveaux[servie.Niveau - 1] + ", forge, ", "\nForgerons : " + forge.Foyers + " foyer", "\nDehors à cette heure :\nForgeron : " }) if (!dit.Contains(mot)) throw Faux("le feuillet ne dit pas « " + mot.Trim() + " » : " + dit);
            if (TexteDuMonde.Interdit(dit) != null || TexteDuMonde.SansUnite(dit) != null) throw Faux("le feuillet est mal écrit : " + dit); Debug.Log("CAPTURE chambery-gens : « " + dit.Replace("\n", " / ") + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-gens", "4-chantier", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Chantier(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); poste.Habitants.Fermer(); poste.Travaux.Viser(null);
            var l = cite.Site.Lots.Where(x => cite.Libre(x) && x.Quartier == "bourg" && x.Etages == 2 && x.Usage != "etable").OrderByDescending(x => x.Largeur * x.Fond).First(); GestesDeCapture.Deposer(cite.port, ClientCite.Batir(SAVOIE, CHAMBERY, l.Rang, "logis")); IEnumerator e;
            for (int j = 0; j < 40 && !(cite.Chantiers.FirstOrDefault()?.Etapes[1].Monte > 0.4); j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; }
            e = Peuplee(cite); while (e.MoveNext()) yield return null; var rues = cite.Rues; var servi = ScenarioBatirChambery.Lue(cite).Chantiers.Single(); var eux = rues.Peuple.Gens.Where(p => p.chantier != null && p.chantier.lot == l.Rang).ToList();
            if (servi.Lot != l.Rang || servi.Bras < 4) throw Faux("le monde ne bâtit pas sur le lot " + l.Rang + " : " + servi.Bras + " bras"); if (eux.Count != servi.Bras) throw Faux(eux.Count + " ouvriers dans la rue pour " + servi.Bras + " bras payés");
            int dehors = eux.Count(p => rues.Suivre(p.Cle, out _, out var i, out _) && i.dehors); if (dehors < servi.Bras * 0.6f) throw Faux(dehors + " ouvriers dehors sur " + servi.Bras);
            e = Montrer(cite, ville, p => p.chantier != null && p.chantier.lot == l.Rang, 24); while (e.MoveNext()) yield return null; var (lui, ecran) = vu; e = ScenarioBatirChambery.Cliquer(ecran); while (e.MoveNext()) yield return null;
            for (var a = AttentesDeCapture.Jusqua(() => poste.Habitants.Passant != null && poste.Habitants.Texte.Contains("\nPayé en grain au chantier d'une maison.\n"), () => "le clic sur un ouvrier ne dit pas qui le paie : « " + poste.Habitants.Texte + " »"); a.MoveNext();) yield return null;
            Debug.Log("CAPTURE chambery-gens : jour " + cite.Etat.Tick + ", " + servi.EtapeDite + ", " + servi.Bras + " bras payés, " + dehors + " dehors ; « " + poste.Habitants.Texte.Replace("\n", " / ") + " »");
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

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
                        Vector3 e = ville.vue.WorldToScreenPoint(corps), part = ville.vue.WorldToViewportPoint(corps); if (part.z <= 0 || part.x < 0.34f || part.x > 0.97f || part.y < 0.26f || part.y > 0.96f) { hors++; continue; } // sous un feuillet
                        var rayon = ville.vue.ScreenPointToRay(e); cite.Viser(rayon, null, out float mur); if (rues.Viser(rayon, mur, pixel) != p) { derriere++; continue; } vu = (p, e); yield break;
                    }
                suivant:;
            }
            throw Faux("aucun d'eux ne se voit : " + eux + " personnes, " + dedans + " à l'abri, " + partis + " en marche ; " + caches + " angles derrière un mur, " + hors + " sous un feuillet, " + derriere + " derrière un autre");
        }
    }
}
