using System;
using System.Collections;
using System.Linq;
using System.Collections.Generic; using System.Globalization; using System.IO; using System.Text.RegularExpressions;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using UnityEngine.TestTools;
using UnityEditor.TestTools;

namespace Forge.Interface.Tests
{
    public sealed class SocleInterfaceTests
    {
        GameObject galerie;
        EventSystem evenements;

        [SetUp] public void Ouvrir()
        {
            galerie = SocleInterface.Creer();
            evenements = galerie.GetComponentInChildren<EventSystem>();
        }

        [TearDown] public void Fermer() => UnityEngine.Object.DestroyImmediate(galerie);

        [UnityTest] public IEnumerator LaSceneReconstruitSesCommandesEnPlay()
        {
            UnityEngine.Object.DestroyImmediate(galerie);
            yield return new EnterPlayMode();
            galerie = new GameObject("Scène du socle", typeof(SocleInterface));
            yield return null;
            evenements = galerie.GetComponentInChildren<EventSystem>();
            LeClicActifNeFermePasLeDossierVoisin();
            UnityEngine.Object.DestroyImmediate(galerie);
            yield return new ExitPlayMode();
        }

        Button Bouton(string nom)
        {
            var bouton = galerie.GetComponentsInChildren<Button>(true).SingleOrDefault(b => b.name == nom);
            Assert.That(bouton, Is.Not.Null, "bouton absent : " + nom);
            return bouton;
        }

        [Test] public void LesPolicesEmbarqueesDistinguentTitresEtLecture()
        {
            var textes = galerie.GetComponentsInChildren<Text>();
            var titre = textes.First(t => t.fontSize == SocleInterface.Titre);
            var corps = textes.First(t => t.fontSize == SocleInterface.Corps);
            Assert.That(titre.font.name, Is.EqualTo("NotoSerif-Regular"));
            Assert.That(corps.font.name, Is.EqualTo("NotoSans-Regular"));
            foreach (var police in new[] { titre.font, corps.font })
            {
                police.RequestCharactersInTexture("ÉÀÇœéèêùî0123456789", 18);
                foreach (char lettre in "ÉÀÇœéèêùî0123456789")
                    Assert.That(police.HasCharacter(lettre), Is.True, lettre.ToString());
            }
        }

        [Test] public void LeThemeRefuseUnJetonInconnu()
        {
            Assert.Throws<ArgumentException>(() => SocleInterface.Couleur("inconnue"));
            ColorUtility.TryParseHtmlString("#E8DDC9", out var papier);
            Assert.That(SocleInterface.Couleur("papier"), Is.EqualTo(papier));
        }

        [Test] public void DeuxDossiersRestentVisiblesEtLaGalerieEstDeclaree()
        {
            foreach (var nom in new[] { "Le domaine", "Le conseil" })
                Assert.That(galerie.GetComponentsInChildren<Image>().Any(p => p.name == nom), Is.True, nom);
            Assert.That(galerie.GetComponentsInChildren<Text>().Any(t => t.text.Contains("aucune partie chargée")), Is.True);
        }

        [Test] public void LeFocusReelChangeLaCouleurDuBouton()
        {
            var bouton = Bouton("Consulter le dossier");
            var normal = bouton.targetGraphic.canvasRenderer.GetColor();
            evenements.SetSelectedGameObject(bouton.gameObject);
            Assert.That(bouton.targetGraphic.canvasRenderer.GetColor(), Is.Not.EqualTo(normal));
            Assert.That(bouton.GetComponent<Outline>().enabled, Is.True);
            evenements.SetSelectedGameObject(null);
            Assert.That(bouton.GetComponent<Outline>().enabled, Is.False);
        }

        [Test] public void UnBoutonInactifNeDeclencheRien()
        {
            var bouton = Bouton("En attente du monde");
            int appels = 0;
            bouton.onClick.AddListener(() => appels++);
            ExecuteEvents.Execute(bouton.gameObject, new PointerEventData(evenements), ExecuteEvents.pointerClickHandler);
            Assert.That(bouton.interactable, Is.False);
            Assert.That(appels, Is.Zero);
        }

        [Test] public void LeClicActifNeFermePasLeDossierVoisin()
        {
            var bouton = Bouton("Consulter le dossier");
            int appels = 0;
            bouton.onClick.AddListener(() => appels++);
            ExecuteEvents.Execute(bouton.gameObject, new PointerEventData(evenements), ExecuteEvents.pointerClickHandler);
            Assert.That(appels, Is.EqualTo(1));
            Assert.That(galerie.GetComponentsInChildren<Text>().Any(t => t.text.Contains("Aucun ordre envoyé")), Is.True);
            DeuxDossiersRestentVisiblesEtLaGalerieEstDeclaree();
        }

        // L'infobulle du socle, entière dans l'écran et jamais sur le point survolé.
        static readonly (string nom, string phrase)[] Phrases = { ("Consulter le dossier", "Ouvre le dossier sans rien envoyer au monde."),
            ("En attente du monde", "Indisponible : aucune partie chargée."), ("Parcourir au clavier", "Passe d'une commande à l'autre avec les flèches ; Entrée agit.") };
        const float ARRONDI = 1e-3f; // l'arrondi flottant, en pixels
        Canvas Toile => galerie.GetComponentsInChildren<Canvas>(true).Single(c => c.name == "Documents");
        const float ECART = Infobulle.ECART_PX; // ce qu'un feuillet laisse libre autour du point survolé
        static Rect Carre(Vector2 p) => new Rect(p.x - ECART, p.y - ECART, 2 * ECART, 2 * ECART);
        static bool Chevauche(Rect r, Vector2 p) => Rect.MinMaxRect(r.xMin + ARRONDI, r.yMin + ARRONDI, r.xMax - ARRONDI, r.yMax - ARRONDI).Overlaps(Carre(p));
        static bool Dedans(Rect r, Rect ecran) => r.xMin >= ecran.xMin - ARRONDI && r.yMin >= ecran.yMin - ARRONDI && r.xMax <= ecran.xMax + ARRONDI && r.yMax <= ecran.yMax + ARRONDI;

        [Test] public void LInfobulleResteEntiereEtLibereLePoint()
        {
            string longue = Phrases.Select(p => p.phrase).OrderByDescending(p => p.Length).First();
            Vector2 unites = Infobulle.Montrer(Toile, longue, Toile.pixelRect.position).rect.size;
            Assert.That(unites.x, Is.GreaterThan(0)); Assert.That(unites.y, Is.GreaterThan(0));
            int juges = 0;
            foreach (var ecran in new[] { new Vector2(1920, 1080), new Vector2(1280, 720) })
            {
                Vector2 taille = unites * (ecran.x / 1920);
                for (int i = 0; i <= ecran.x / 20; i++)
                    for (int j = 0; j <= ecran.y / 20; j++, juges++)
                    {
                        var p = new Vector2(i * 20, j * 20); Rect r = Infobulle.Placer(p, taille, ecran);
                        if (!Dedans(r, new Rect(Vector2.zero, ecran)) || Chevauche(r, p)) Assert.Fail("écran " + ecran + ", point " + p + " : feuillet " + r);
                    }
                // Trop grand pour tenir d'un côté du point, il se cale au bord : entier, quitte à passer sur le point.
                foreach (var grand in new[] { new Vector2(ecran.x / 2, taille.y), new Vector2(taille.x, ecran.y / 2) }) { Rect r = Infobulle.Placer(ecran / 2, grand, ecran); Assert.That(r.size, Is.EqualTo(grand)); Assert.That(Dedans(r, new Rect(Vector2.zero, ecran)), Is.True, "écran " + ecran + " : grand feuillet " + r); }
            }
            Assert.That(juges, Is.EqualTo(97 * 55 + 65 * 37), "points jugés");
        }

        // Une zone à éviter : le feuillet qui la recouvrirait passe au-dessus d'elle à `ECART_PX`, sinon au-dessous, sinon à sa droite, sinon à sa gauche, toujours dans l'écran ;
        // sans zone, ou loin d'elle, il reste où il était posé.
        [Test] public void LInfobulleEviteUneZone()
        {
            var ecran = new Vector2(1920, 1080); var taille = new Vector2(400, 100); var point = new Vector2(900, 80); var toutl = new Rect(Vector2.zero, ecran);
            Rect sans = Infobulle.Placer(point, taille, ecran); Assert.That(Infobulle.Placer(point, taille, ecran, null), Is.EqualTo(sans));
            Assert.That(Infobulle.Placer(point, taille, ecran, new Rect(0, 600, 100, 100)), Is.EqualTo(sans), "une zone loin du feuillet le déplace");
            // Sans place dessous, le feuillet est posé au-dessus du point, à `ECART` : la zone le recouvre.
            foreach (var (zone, attendu, cote) in new[] {
                (new Rect(700, 120, 600, 200), new Rect(sans.x, 320 + ECART, 400, 100), "au-dessus"),
                (new Rect(700, 130, 600, 850), new Rect(sans.x, 130 - ECART - 100, 400, 100), "au-dessous"),
                (new Rect(700, 110, 600, 900), new Rect(1300 + ECART, sans.y, 400, 100), "à droite"),
                (new Rect(700, 110, 1200, 900), new Rect(700 - ECART - 400, sans.y, 400, 100), "à gauche"),
                (new Rect(10, 0, 1900, 1080), sans, "nulle part") })
            {
                Assert.That(sans.Overlaps(zone) || cote == "nulle part", Is.True, cote + " : échantillon faussé, la zone ne recouvre pas le feuillet " + sans);
                Rect r = Infobulle.Placer(point, taille, ecran, zone); Assert.That(r, Is.EqualTo(attendu), cote); Assert.That(Dedans(r, toutl), Is.True, cote + " : hors de l'écran " + r);
            }
            int juges = 0; var cadre = new Rect(800, 400, 400, 300);
            for (int i = 0; i <= ecran.x / 40; i++) for (int j = 0; j <= ecran.y / 40; j++, juges++)
            {
                var p = new Vector2(i * 40, j * 40); Rect r = Infobulle.Placer(p, taille, ecran, cadre);
                if (!Dedans(r, toutl) || r.Overlaps(cadre)) Assert.Fail("point " + p + " : feuillet " + r + " hors de l'écran ou sur la zone " + cadre);
            }
            Assert.That(juges, Is.EqualTo(49 * 28), "points jugés");
        }

        [Test] public void UneCommandeRefuseUnePhraseVide()
        {
            Transform domaine = galerie.GetComponentsInChildren<Image>().Single(i => i.name == "Le domaine").transform;
            foreach (var p in new[] { "", "   ", "\n" })
            {
                var refus = Assert.Throws<ArgumentException>(() => SocleInterface.Commande(domaine, "Commande sans phrase", 24, 540, null, true, p));
                StringAssert.Contains("Commande sans phrase", refus.Message);
                Assert.That(domaine.Cast<Transform>().Count(t => t.name == "Commande sans phrase"), Is.Zero, "enfant laissé par « " + p + " »");
            }
            Assert.Throws<ArgumentException>(() => Infobulle.Montrer(Toile, "", Toile.pixelRect.center));
            Assert.That(SocleInterface.Commande(domaine, "Sans phrase", 24, 540, null).GetComponent<Infobulle>(), Is.Null);
            Assert.That(SocleInterface.Commande(domaine, "Avec phrase", 24, 600, null, true, "Fait ceci.").GetComponent<Infobulle>().Phrase, Is.EqualTo("Fait ceci."));
        }

        [Test] public void LaGalerieMontreLInfobulleSurSesCommandes()
        {
            Canvas toile = Toile; Canvas.ForceUpdateCanvases();
            var coins = new Vector3[4];
            foreach (var (nom, phrase) in Phrases)
            {
                var bouton = Bouton(nom); ((RectTransform)bouton.transform).GetWorldCorners(coins);
                Vector2 point = RectTransformUtility.WorldToScreenPoint(null, (coins[0] + coins[2]) / 2);
                ExecuteEvents.Execute(bouton.gameObject, new PointerEventData(evenements) { position = point }, ExecuteEvents.pointerEnterHandler);
                var feuillets = toile.GetComponentsInChildren<RectTransform>().Where(t => t.name == "Infobulle").ToArray();
                Assert.That(feuillets.Length, Is.EqualTo(1), nom);
                Assert.That(feuillets[0].GetComponentInChildren<Text>().text, Is.EqualTo(phrase));
                feuillets[0].GetWorldCorners(coins);
                var ecran = coins.Select(c => RectTransformUtility.WorldToScreenPoint(null, c)).ToArray();
                Rect r = Rect.MinMaxRect(ecran.Min(e => e.x), ecran.Min(e => e.y), ecran.Max(e => e.x), ecran.Max(e => e.y));
                Assert.That(Dedans(r, toile.pixelRect), Is.True, nom + " : feuillet " + r + " hors de " + toile.pixelRect);
                Assert.That(Chevauche(r, point), Is.False, nom + " : feuillet " + r + " sur le point " + point);
                ExecuteEvents.Execute(bouton.gameObject, new PointerEventData(evenements) { position = point }, ExecuteEvents.pointerExitHandler);
                Assert.That(feuillets[0].gameObject.activeSelf, Is.False, nom);
            }
            Assert.That(galerie.GetComponentsInChildren<Canvas>(true).Length, Is.EqualTo(1));
            Assert.That(toile.transform.Find("Infobulle").GetComponentsInChildren<Graphic>(true).Where(g => g.raycastTarget), Is.Empty);
        }

        // La langue du cabinet : ses jetons, leurs contrastes, ses matières.
        static readonly CultureInfo Fr = CultureInfo.GetCultureInfo("fr-FR");
        static string DA() => File.ReadAllText(Path.GetFullPath(Path.Combine(Application.dataPath, "../../../docs/interface/DA.md")));
        // Les lignes des tableaux de jetons de la DA : nom, hex, et la colonne « Contraste mesuré » quand le tableau en a une.
        static List<(string nom, string hex, string contraste)> JetonsDeLaDA()
        {
            var lus = new List<(string, string, string)>();
            foreach (string ligne in DA().Split('\n'))
            {
                var m = Regex.Match(ligne, "^\\|\\s*`?([a-z][a-z-]*)`?\\s*\\|\\s*`(#[0-9A-Fa-f]{6})`");
                if (m.Success) { string[] c = ligne.Split('|'); lus.Add((m.Groups[1].Value, m.Groups[2].Value, c.Length >= 6 ? c[4] : "")); }
            }
            return lus;
        }

        [Test] public void LesJetonsSontCeuxDeLaRevision()
        {
            var lus = JetonsDeLaDA(); Assert.That(lus, Is.Not.Empty, "échantillon vide : aucune ligne de jeton lue dans la DA");
            CollectionAssert.AreEquivalent(lus.Select(l => l.nom).ToArray(), SocleInterface.Jetons.ToArray());
            foreach (var (nom, hex, _) in lus) { ColorUtility.TryParseHtmlString(hex, out var attendue); Assert.That(SocleInterface.Couleur(nom), Is.EqualTo(attendue), nom); }
        }

        // Les écus et les couleurs des pays se composent hors du fil de l'écran : leurs teintes s'y lisent, les mêmes qu'ici.
        [Test] public void Une_teinte_se_lit_hors_du_fil_de_l_ecran()
        {
            (Color, Color, Color, Color) Teintes() => (SocleInterface.Couleur("or"), CalquesCarte.LisereDuPigment(SocleInterface.PigmentsDesPays[0]), SocleInterface.LisereDeLEnsemble("Saint-Empire"), CouleursDesPays.SansPays);
            Assert.That(System.Threading.Tasks.Task.Run(Teintes).Result, Is.EqualTo(Teintes()));
        }

        [Test] public void ChaquePaireDeclareeTientSonSeuil()
        {
            Assert.That(SocleInterface.Refuse(SocleInterface.Paires), Is.Null);
            int lus = 0;
            foreach (var (nom, _, contraste) in JetonsDeLaDA())
                foreach (Match m in Regex.Matches(contraste, "`([a-z-]+)` dessus : (\\d+,\\d):1|sur `([a-z-]+)` : (\\d+,\\d):1"))
                {
                    bool dessus = m.Groups[1].Success; string autre = dessus ? m.Groups[1].Value : m.Groups[3].Value;
                    double dit = double.Parse(dessus ? m.Groups[2].Value : m.Groups[4].Value, Fr), mesure = SocleInterface.Contraste(SocleInterface.Couleur(dessus ? autre : nom), SocleInterface.Couleur(dessus ? nom : autre));
                    Assert.That(Math.Round(mesure, 1, MidpointRounding.AwayFromZero), Is.EqualTo(dit).Within(1e-9), nom + " et " + autre); lus++;
                }
            Assert.That(lus, Is.EqualTo(Regex.Matches(DA(), "\\d,\\d:1 \\|").Count).And.GreaterThan(8), "contrastes lus dans la DA");
            string refus = SocleInterface.Refuse(SocleInterface.Paires.Concat(new[] { ("or-vieilli", "papier", SocleInterface.Usage.Texte) }));
            StringAssert.Contains("or-vieilli sur papier", refus); StringAssert.Contains("2,0:1", refus);
            Assert.Throws<ArgumentException>(() => SocleInterface.Refuse(new[] { ("inconnu", "papier", SocleInterface.Usage.Texte) }));
        }

        // Chaque plaque se peint deux fois de la même façon, malgré le hasard, et tient dans la taille qu'elle déclare.
        [Test] public void LesMatieresNaissentSansAlea()
        {
            var plaques = (Plaque[])Enum.GetValues(typeof(Plaque)); Assert.That(plaques, Is.Not.Empty);
            foreach (var plaque in plaques)
            {
                UnityEngine.Random.InitState(1); var une = MatieresCabinet.Peindre(plaque); UnityEngine.Random.InitState(2); var deux = MatieresCabinet.Peindre(plaque); var peinte = MatieresCabinet.De(plaque);
                Assert.That(une, Is.EqualTo(deux), plaque + " dépend du hasard"); Assert.That(une.Any(c => c.a > 0), Is.True, plaque + " ne se voit pas"); Assert.That(une.Length, Is.EqualTo(peinte.texture.width * peinte.texture.height), plaque.ToString()); Assert.That(MatieresCabinet.De(plaque), Is.SameAs(peinte));
            }
        }

        [Test] public void LeSceauEstDeLaCireDuJeton()
        {
            var sceau = SocleInterface.Sceau(Toile.transform, 0, 0); Assert.That(sceau.rectTransform.sizeDelta, Is.EqualTo(new Vector2(28, 28))); Assert.That(sceau.raycastTarget, Is.False);
            Color32 sang = SocleInterface.Couleur("sang"); double rouge = 0, vert = 0, bleu = 0; int opaques = 0;
            foreach (var p in sceau.sprite.texture.GetPixels32().Where(p => p.a == 255)) { rouge += p.r; vert += p.g; bleu += p.b; opaques++; }
            Assert.That(opaques, Is.GreaterThan(1000)); Assert.That(Math.Max(Math.Abs(rouge / opaques - sang.r), Math.Max(Math.Abs(vert / opaques - sang.g), Math.Abs(bleu / opaques - sang.b))), Is.LessThan(12), "moyenne de la cire");
        }

        [Test] public void LInfobulleDUnObjetAuCoinResteEntiere()
        {
            Canvas toile = Toile; string longue = Phrases.Select(p => p.phrase).OrderByDescending(p => p.Length).First(); var feuillet = Infobulle.Montrer(toile, longue, toile.pixelRect.position);
            Assert.That(feuillet.GetComponentsInChildren<Image>(true).Any(i => i.sprite == MatieresCabinet.De(Plaque.Infobulle)), Is.True, "le feuillet n'a pas sa matière");
            Assert.That(feuillet.GetComponentsInChildren<Graphic>(true).Where(g => g.raycastTarget), Is.Empty);
            Vector2 unites = feuillet.rect.size; int cas = 0;
            foreach (var ecran in new[] { new Vector2(1920, 1080), new Vector2(1280, 720) })
            {
                float echelle = ecran.x / 1920; Vector2 objet = Vector2.one * (Pieces.BOUTON * echelle), taille = unites * echelle;
                foreach (var coin in new[] { Vector2.zero, Vector2.right, Vector2.up, Vector2.one })
                {
                    var carre = new Rect(Vector2.Scale(ecran - objet, coin), objet); Vector2 p = carre.center; Rect r = Infobulle.Placer(p, taille, ecran); cas++;
                    Assert.That(Dedans(r, new Rect(Vector2.zero, ecran)), Is.True, "écran " + ecran + " coin " + coin + " : feuillet " + r);
                    Assert.That(Rect.MinMaxRect(r.xMin + ARRONDI, r.yMin + ARRONDI, r.xMax - ARRONDI, r.yMax - ARRONDI).Overlaps(carre), Is.False, "écran " + ecran + " coin " + coin + " : feuillet " + r + " sur l'objet " + carre);
                    Assert.That(new Rect(p, taille).Overlaps(carre), Is.True, "contre-épreuve : sans l'écart, le feuillet chevauche l'objet");
                }
            }
            Assert.That(cas, Is.EqualTo(8));
        }
    }
}
