using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Un lieu tel que sa carte le montre. `Signes` : ce qui y est bâti ; `Faits` : ce qui y arrive ; `Ecu` : les armes de son pays quand il n'est pas celui du bourg.
    sealed class LieuMontre { internal int Rang; internal string Nom, Habitants, Reserve; internal Ton Ton; internal Texture Ecu; internal Bulle Bulle; internal readonly List<string> Signes = new List<string>(), Faits = new List<string>(); }
    // Une place à bâtir : ce qui y est, où en est son chantier (`Part`, nul sans), s'il est commandé pour demain, et si c'est la spécialité de la province. Libre, elle n'a que son geste.
    sealed class PlaceMontree { internal string Nom, Icone; internal Bulle Bulle; internal float? Part; internal bool Commandee, Specialite; internal Geste Libre; }
    // Une part d'une barre : ce qu'elle pèse et sa teinte.
    readonly struct PartDeBarre { internal readonly double Poids; internal readonly string Jeton; internal PartDeBarre(double poids, string jeton) { Poids = poids; Jeton = jeton; } }

    // La souris entre dans une pièce, ou en sort. Une pièce qui se cache sous elle la perd.
    sealed class PieceSurvolee : MonoBehaviour, IPointerEnterHandler, IPointerExitHandler
    {
        internal Action<bool> Change; bool dessus;
        public void OnPointerEnter(PointerEventData _) => Dire(true);
        public void OnPointerExit(PointerEventData _) => Dire(false);
        void OnDisable() => Dire(false);
        void Dire(bool ici) { if (dessus == ici) return; dessus = ici; Change?.Invoke(ici); }
    }

    // Les pièces que la page de la province est seule à employer : la vue et ses armes, la rangée de chiffres, les cartes des lieux, les places à bâtir, les deux barres du grain, les
    // cases des modificateurs. Elles se bâtissent une fois dans la feuille qui les montre et se récrivent à chaque lecture ; la page les pose par `Feuille.Piece`.
    sealed class PiecesDeProvince
    {
        internal readonly Transform Parent; internal readonly VueDeProvince Vue; internal readonly RangeeDeChiffres Chiffres; internal readonly CartesDesLieux Lieux; internal readonly CasesDesPlaces Places; internal readonly BarresDuGrain Grain; internal readonly CasesDesModificateurs Modificateurs;
        internal PiecesDeProvince(RectTransform parent, float largeur, PhotosDeProvince photos, Action<int?> survoler, Action<int> choisir)
        {
            Parent = parent; Vue = new VueDeProvince(parent, largeur, photos); Chiffres = new RangeeDeChiffres(parent, largeur); Lieux = new CartesDesLieux(parent, largeur, photos, survoler, choisir); Places = new CasesDesPlaces(parent, largeur); Grain = new BarresDuGrain(parent, largeur); Modificateurs = new CasesDesModificateurs(parent, largeur);
        }

        // Une image derrière laquelle son cadre reste creux, tant qu'elle n'est pas prise.
        static RawImage Fenetre(RectTransform cadre, float retrait) { var image = Pieces.Couvrir(cadre, "Vue", retrait, retrait, retrait, retrait).gameObject.AddComponent<RawImage>(); image.raycastTarget = false; image.enabled = false; return image; }
        static RawImage Signe(Transform parent, string nom, float x, float y, float cote, float haut = 0) { var i = SocleInterface.Cadre(parent, nom, x, y, cote, haut > 0 ? haut : cote).gameObject.AddComponent<RawImage>(); i.raycastTarget = false; i.enabled = false; return i; }
        static void Montrer(RawImage image, Texture texture) { image.enabled = texture != null; if (image.texture != texture) image.texture = texture; }
        static void Ecrire(Text texte, string contenu, Ton ton) { if (texte.text != contenu) texte.text = contenu; texte.color = Pieces.Couleur(ton); }

        // La vue du bourg, et à son pied les armes et le nom de son pays, la maison qui le tient, et les écus des autres pays de la province.
        internal sealed class VueDeProvince
        {
            // `OMBRE` : d'où, depuis le bas, l'image s'assombrit : assez haut pour que le nom du pays se lise sur un sable clair ou sur la neige.
            internal const float HAUTEUR = 188; const float ECU = 46, PETIT_ECU = 22, OMBRE = 124; const int AUTRES = 6;
            internal readonly RectTransform Cadre; readonly RawImage ecu; readonly Text pays, maison; readonly Infobulle bulle; readonly List<(RawImage image, Infobulle bulle)> autres = new List<(RawImage, Infobulle)>(); readonly float largeur;
            internal VueDeProvince(RectTransform parent, float largeur, PhotosDeProvince photos)
            {
                this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Vue de la province", 0, 0, largeur, HAUTEUR); Pieces.Habiller(Cadre, Plaque.Rail, true); bulle = Cadre.gameObject.AddComponent<Infobulle>(); var image = Fenetre(Cadre, 1); photos?.Vue(image);
                var ombre = Pieces.Couvrir(Cadre, "Ombre", 1, HAUTEUR - OMBRE, 1, 1); Pieces.Habiller(ombre, Plaque.Voile); float haut = ECU * Blasons.PROPORTION; ecu = Signe(Cadre, "Écu", 10, HAUTEUR - 9 - haut, ECU, haut);
                pays = Pieces.Ecrire(Cadre, "Pays", "", ECU + 20, HAUTEUR - 54, 0, 26, Pieces.GRAND, Ton.Titre, serif: true); maison = Pieces.Ecrire(Cadre, "Maison", "", ECU + 20, HAUTEUR - 30, 0, 18, 13); foreach (var t in new[] { pays, maison }) { var o = t.gameObject.AddComponent<Shadow>(); o.effectColor = new Color(0, 0, 0, .8f); o.effectDistance = new Vector2(1, -1); }
            }
            internal void Ecrire(string duPays, string deLaMaison, Texture armes, Bulle dit, IReadOnlyList<(Texture ecu, Bulle dit)> desAutres)
            {
                bulle.contenu = dit; Montrer(ecu, armes); int n = Mathf.Min(AUTRES, desAutres.Count); float libre = largeur - ECU - 30 - n * (PETIT_ECU + 5); pays.rectTransform.sizeDelta = new Vector2(libre, 26); maison.rectTransform.sizeDelta = new Vector2(libre, 18); Pieces.Couper(pays, duPays, libre); Pieces.Couper(maison, deLaMaison ?? "", libre);
                float haut = PETIT_ECU * Blasons.PROPORTION; while (autres.Count < n) { var i = Signe(Cadre, "Autre pays", 0, HAUTEUR - 10 - haut, PETIT_ECU, haut); i.raycastTarget = true; autres.Add((i, i.gameObject.AddComponent<Infobulle>())); }
                for (int k = 0; k < autres.Count; k++) { var (image, b) = autres[k]; bool sert = k < n; if (image.gameObject.activeSelf != sert) image.gameObject.SetActive(sert); if (!sert) continue; Montrer(image, desAutres[k].ecu); b.contenu = desAutres[k].dit; image.rectTransform.anchoredPosition = new Vector2(largeur - 10 - (n - k) * PETIT_ECU - (n - 1 - k) * 5, image.rectTransform.anchoredPosition.y); }
            }
        }

        // Des valeurs sur une ligne, chacune avec son icône : la place que leurs textes laissent se partage entre elles.
        internal sealed class RangeeDeChiffres
        {
            internal const float HAUTEUR = 34; const float ICONE = 22, ENTRE = 6;
            internal readonly RectTransform Cadre; readonly float largeur; readonly List<(RectTransform cadre, RawImage icone, Text valeur, Infobulle bulle, Image trait)> cases = new List<(RectTransform, RawImage, Text, Infobulle, Image)>();
            // Cachée tant que son écran ne la pose pas.
            internal RangeeDeChiffres(RectTransform parent, float largeur) { this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Chiffres", 0, 0, largeur, HAUTEUR); Pieces.Habiller(Cadre, Plaque.Rail); Cadre.gameObject.SetActive(false); }
            internal void Ecrire(params (string icone, string valeur, Ton ton, Bulle bulle)[] chiffres)
            {
                while (cases.Count < chiffres.Length)
                {
                    var c = SocleInterface.Cadre(Cadre, "Chiffre", 0, 0, 0, HAUTEUR); var surface = c.gameObject.AddComponent<Image>(); surface.color = Color.clear; var icone = Signe(c, "Signe", 0, (HAUTEUR - ICONE) / 2, ICONE); var valeur = Pieces.Ecrire(c, "Valeur", "", 0, 0, 0, HAUTEUR, 15, Ton.Titre);
                    var trait = SocleInterface.Cadre(c, "Trait", 0, 7, 1, HAUTEUR - 14).gameObject.AddComponent<Image>(); trait.color = SocleInterface.Couleur("trait"); trait.raycastTarget = false; trait.enabled = cases.Count > 0; cases.Add((c, icone, valeur, c.gameObject.AddComponent<Infobulle>(), trait));
                }
                float prise = 0; for (int k = 0; k < chiffres.Length; k++) { var (_, icone, valeur, bulle, _) = cases[k]; var (signe, dit, ton, contenu) = chiffres[k]; Montrer(icone, SocleInterface.Planche(signe)); PiecesDeProvince.Ecrire(valeur, dit, ton); bulle.contenu = contenu; prise += ICONE + ENTRE + Mathf.Ceil(valeur.preferredWidth); }
                // Des places entières : posés entre deux points, un signe et un nombre se flouent.
                float marge = Mathf.Floor(Mathf.Max(0, largeur - prise) / (2 * chiffres.Length)), x = Mathf.Max(0, Mathf.Floor((largeur - prise) / 2 - marge * chiffres.Length));
                for (int k = 0; k < cases.Count; k++)
                {
                    var (c, icone, valeur, _, _) = cases[k]; bool sert = k < chiffres.Length; if (c.gameObject.activeSelf != sert) c.gameObject.SetActive(sert); if (!sert) continue; float ecrit = Mathf.Ceil(valeur.preferredWidth), l = 2 * marge + ICONE + ENTRE + ecrit;
                    c.anchoredPosition = new Vector2(x, 0); c.sizeDelta = new Vector2(l, HAUTEUR); icone.rectTransform.anchoredPosition = new Vector2(marge, icone.rectTransform.anchoredPosition.y); valeur.rectTransform.anchoredPosition = new Vector2(marge + ICONE + ENTRE, 0); valeur.rectTransform.sizeDelta = new Vector2(ecrit + 1, HAUTEUR); x += l;
                }
            }
        }

        // Une carte par lieu : son image, ce qui y est bâti, son nom, ses habitants et ce qu'il a à manger. La carte de la province et celles-ci se répondent : un lieu survolé
        // ou choisi d'un côté s'allume de l'autre.
        internal sealed class CartesDesLieux
        {
            internal const int COLONNES = 3; internal const float HAUTEUR = 82, ECART = 4;
            internal readonly RectTransform Cadre; readonly float largeur; readonly PhotosDeProvince photos; readonly Action<int?> survoler; readonly Action<int> choisir; readonly List<CarteDeLieu> cartes = new List<CarteDeLieu>(); int montrees; int? designe = -1, choisi = -1;
            internal CartesDesLieux(RectTransform parent, float largeur, PhotosDeProvince photos, Action<int?> survoler, Action<int> choisir) { this.largeur = largeur; this.photos = photos; this.survoler = survoler; this.choisir = choisir; Cadre = SocleInterface.Cadre(parent, "Lieux de la province", 0, 0, largeur, 0); }
            // Pose les cartes et rend la hauteur qu'elles prennent.
            internal float Ecrire(IReadOnlyList<LieuMontre> lieux)
            {
                float l = (largeur - (COLONNES - 1) * ECART) / COLONNES; while (cartes.Count < lieux.Count) cartes.Add(new CarteDeLieu(Cadre, l, survoler, choisir)); montrees = lieux.Count;
                for (int k = 0; k < cartes.Count; k++) { var c = cartes[k]; bool sert = k < lieux.Count; if (c.Cadre.gameObject.activeSelf != sert) c.Cadre.gameObject.SetActive(sert); if (!sert) continue; c.Cadre.anchoredPosition = new Vector2(k % COLONNES * (l + ECART), -(k / COLONNES) * (HAUTEUR + ECART)); c.Ecrire(lieux[k]); photos?.Vignette(c.Image, lieux[k].Rang); }
                int? d = designe, s = choisi; designe = choisi = -1; Eclairer(d, s); float h = (lieux.Count + COLONNES - 1) / COLONNES * (HAUTEUR + ECART) - ECART; Cadre.sizeDelta = new Vector2(largeur, h); return h;
            }
            // Le rang du lieu allumé comme choisi ; nul sans.
            internal int? Choisi => choisi;
            // Le lieu désigné et le lieu choisi, par leur rang. À chaque image : ne touche que ce qui change.
            internal void Eclairer(int? leDesigne, int? leChoisi) { if (designe == leDesigne && choisi == leChoisi) return; designe = leDesigne; choisi = leChoisi; for (int k = 0; k < montrees; k++) cartes[k].Eclairer(cartes[k].Rang == leDesigne, cartes[k].Rang == leChoisi); }
        }

        sealed class CarteDeLieu
        {
            const float IMAGE = 46, SIGNE = 17, ECU = 17, PETITE = 13, CADRE = 2;
            internal readonly RectTransform Cadre; internal readonly RawImage Image; internal int Rang { get; private set; } readonly RawImage[] signes = new RawImage[2], faits = new RawImage[2]; readonly RawImage ecu, tetes, sac; readonly Text nom, habitants, reserve; readonly Infobulle bulle; readonly Image contour; readonly float largeur; string ecrit;
            internal CarteDeLieu(RectTransform parent, float largeur, Action<int?> survoler, Action<int> choisir)
            {
                this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Lieu", 0, 0, largeur, CartesDesLieux.HAUTEUR); var fond = Pieces.Habiller(Cadre, Plaque.Bouton, true); var bouton = Cadre.gameObject.AddComponent<Button>(); bouton.targetGraphic = fond; bouton.transition = Selectable.Transition.SpriteSwap; bouton.navigation = new Navigation { mode = Navigation.Mode.None };
                bouton.spriteState = new SpriteState { highlightedSprite = MatieresCabinet.De(Plaque.Survol), pressedSprite = MatieresCabinet.De(Plaque.Presse) }; bouton.onClick.AddListener(() => choisir(Rang)); bulle = Cadre.gameObject.AddComponent<Infobulle>(); Cadre.gameObject.AddComponent<PieceSurvolee>().Change = dessus => survoler(dessus ? Rang : (int?)null);
                var creux = SocleInterface.Cadre(Cadre, "Image", CADRE, CADRE, largeur - 2 * CADRE, IMAGE); creux.gameObject.AddComponent<Image>().color = SocleInterface.Couleur("creux"); creux.GetComponent<Image>().raycastTarget = false; Image = Fenetre(creux, 0);
                var ombre = Pieces.Couvrir(creux, "Ombre", 0, IMAGE - 24, 0, 0); Pieces.Habiller(ombre, Plaque.Voile); for (int k = 0; k < signes.Length; k++) { signes[k] = Signe(creux, "Bâti", 3 + k * (SIGNE + 1), IMAGE - SIGNE - 1, SIGNE); faits[k] = Signe(creux, "Fait", 3 + k * (SIGNE + 1), 3, SIGNE); }
                ecu = Signe(creux, "Écu", largeur - 2 * CADRE - ECU - 4, 4, ECU, ECU * Blasons.PROPORTION); nom = Pieces.Ecrire(Cadre, "Nom", "", 7, CADRE + IMAGE, largeur - 14, 18, 13, Ton.Titre); const float PIED = 65;
                tetes = Signe(Cadre, "Habitants", 6, PIED, PETITE); habitants = Pieces.Ecrire(Cadre, "Habitants", "", 22, PIED - 1, 0, 14, Pieces.PETIT, Ton.Sourd); sac = Signe(Cadre, "Réserve", 0, PIED, PETITE); reserve = Pieces.Ecrire(Cadre, "Réserve", "", 0, PIED - 1, 0, 14, Pieces.PETIT, Ton.Sourd);
                Montrer(tetes, SocleInterface.Planche("ModesDeCarte/population")); Montrer(sac, SocleInterface.Planche("ModesDeCarte/vivres")); contour = Pieces.Habiller(Pieces.Couvrir(Cadre, "Contour"), Plaque.Foyer); contour.enabled = false;
            }
            internal void Ecrire(LieuMontre l)
            {
                Rang = l.Rang; Cadre.name = "Lieu " + l.Nom; bulle.contenu = l.Bulle; if (ecrit != l.Nom) { ecrit = l.Nom; Pieces.Couper(nom, l.Nom, largeur - 14); } Montrer(ecu, l.Ecu); for (int k = 0; k < signes.Length; k++) { Montrer(signes[k], k < l.Signes.Count ? SocleInterface.Planche(l.Signes[k]) : null); Montrer(faits[k], k < l.Faits.Count ? SocleInterface.Planche(l.Faits[k]) : null); }
                PiecesDeProvince.Ecrire(habitants, l.Habitants, Ton.Sourd); PiecesDeProvince.Ecrire(reserve, l.Reserve, l.Ton); float gens = Mathf.Ceil(habitants.preferredWidth), grain = Mathf.Ceil(reserve.preferredWidth); habitants.rectTransform.sizeDelta = new Vector2(gens + 1, 14);
                reserve.rectTransform.sizeDelta = new Vector2(grain + 1, 14); reserve.rectTransform.anchoredPosition = new Vector2(largeur - 7 - grain, reserve.rectTransform.anchoredPosition.y); sac.rectTransform.anchoredPosition = new Vector2(largeur - 7 - grain - PETITE - 3, sac.rectTransform.anchoredPosition.y);
            }
            // Un contour d'ivoire, comme le cercle de la carte : plein sur le lieu choisi, léger sur celui que la souris désigne.
            internal void Eclairer(bool designe, bool choisi) { contour.enabled = designe || choisi; contour.color = new Color(1, 1, 1, choisi ? 1 : .5f); }
        }

        // Les places à bâtir de la province, une case chacune : un bâtiment, un chantier et sa jauge, ce qui s'ouvre demain sous un sablier, puis les places libres, qui s'offrent d'un
        // clic. Un bord d'or désigne la spécialité.
        internal sealed class CasesDesPlaces
        {
            internal const float COTE = 36, ECART = 4; const float ICONE = 28, EN_COURS = 22, SABLIER = 15;
            internal readonly RectTransform Cadre; readonly float largeur; readonly List<CaseDePlace> prises = new List<CaseDePlace>(); readonly List<BoutonIcone> libres = new List<BoutonIcone>();
            internal CasesDesPlaces(RectTransform parent, float largeur) { this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Places de la province", 0, 0, largeur, COTE); Cadre.gameObject.SetActive(false); }
            // Pose les cases et rend la hauteur qu'elles prennent.
            internal float Ecrire(IReadOnlyList<PlaceMontree> places)
            {
                int parLigne = Mathf.Max(1, (int)((largeur + ECART) / (COTE + ECART))), p = 0, l = 0;
                for (int k = 0; k < places.Count; k++)
                {
                    float x = k % parLigne * (COTE + ECART), y = k / parLigne * (COTE + ECART); var place = places[k];
                    if (place.Libre != null) { if (l == libres.Count) libres.Add(new BoutonIcone(Cadre, COTE, COTE, 16)); var libre = libres[l++]; libre.Montrer(true); libre.Placer(x, y).Regler(place.Libre); }
                    else { if (p == prises.Count) prises.Add(new CaseDePlace(Cadre)); prises[p++].Ecrire(place, x, y); }
                }
                for (; p < prises.Count; p++) if (prises[p].Cadre.gameObject.activeSelf) prises[p].Cadre.gameObject.SetActive(false); for (; l < libres.Count; l++) libres[l].Montrer(false);
                float h = Mathf.Max(1, (places.Count + parLigne - 1) / parLigne) * (COTE + ECART) - ECART; Cadre.sizeDelta = new Vector2(largeur, h); return h;
            }

            sealed class CaseDePlace
            {
                internal readonly RectTransform Cadre; readonly RawImage icone, sablier; readonly Image rail, plein, bord; readonly Infobulle bulle;
                internal CaseDePlace(RectTransform parent)
                {
                    Cadre = SocleInterface.Cadre(parent, "Place", 0, 0, COTE, COTE); Pieces.Habiller(Cadre, Plaque.Rail, true); bulle = Cadre.gameObject.AddComponent<Infobulle>(); icone = Signe(Cadre, "Signe", 0, 0, ICONE); sablier = Signe(Cadre, "Sablier", COTE - SABLIER - 2, COTE - SABLIER - 2, SABLIER);
                    (rail, plein) = Feuille.PoserUneJauge(Cadre); rail.rectTransform.anchoredPosition = new Vector2(3, -(COTE - 10)); rail.rectTransform.sizeDelta = new Vector2(COTE - 6, 7); bord = Pieces.Habiller(Pieces.Couvrir(Cadre, "Spécialité"), Plaque.Foyer); bord.color = SocleInterface.Couleur("or-clair");
                }
                internal void Ecrire(PlaceMontree p, float x, float y)
                {
                    if (!Cadre.gameObject.activeSelf) Cadre.gameObject.SetActive(true); Cadre.name = p.Nom; Cadre.anchoredPosition = new Vector2(x, -y); bulle.contenu = p.Bulle; bool enCours = p.Part != null; float cote = enCours ? EN_COURS : ICONE; Montrer(icone, SocleInterface.Planche(p.Icone));
                    icone.color = new Color(1, 1, 1, p.Commandee ? .5f : enCours ? .8f : 1); icone.rectTransform.sizeDelta = new Vector2(cote, cote); icone.rectTransform.anchoredPosition = new Vector2((COTE - cote) / 2, enCours ? -3 : -(COTE - cote) / 2); Montrer(sablier, p.Commandee ? SocleInterface.Planche("AlertesEtOrdres/sablier") : null);
                    if (rail.gameObject.activeSelf != enCours) rail.gameObject.SetActive(enCours); if (p.Part is float part) Feuille.Remplir(plein, COTE - 6, part, Ton.Normal); bord.enabled = p.Specialite;
                }
            }
        }

        // Ce qui entre et ce qui sort, une barre chacun, à la même échelle : la plus longue remplit la sienne. Une barre est faite de ses parts, bout à bout.
        internal sealed class BarresDuGrain
        {
            internal const float HAUTEUR = 2 * RANG; const float RANG = 26, BARRE = 12, DEBUT = 82, TOTAL = 76;
            internal readonly RectTransform Cadre; readonly float largeur; readonly Barre[] barres;
            sealed class Barre { internal Text Nom, Total; internal RectTransform Rail; internal Infobulle Bulle; internal readonly List<Image> Parts = new List<Image>(); }
            internal BarresDuGrain(RectTransform parent, float largeur)
            {
                this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Barres du grain", 0, 0, largeur, HAUTEUR); barres = new Barre[2];
                for (int k = 0; k < 2; k++)
                {
                    var r = SocleInterface.Cadre(Cadre, k == 0 ? "Ce qui entre" : "Ce qui sort", 0, k * RANG, largeur, RANG); r.gameObject.AddComponent<Image>().color = Color.clear; var icone = Signe(r, "Signe", 6, (RANG - Pieces.ICONE) / 2, Pieces.ICONE); Montrer(icone, SocleInterface.Planche(k == 0 ? "BarreDuPays/grain" : "AlertesEtOrdres/famine"));
                    barres[k] = new Barre { Nom = Pieces.Ecrire(r, "Nom", k == 0 ? "Entre" : "Sort", 33, 0, 46, RANG), Rail = Pieces.Habiller(SocleInterface.Cadre(r, "Rail", DEBUT, (RANG - BARRE) / 2, largeur - DEBUT - TOTAL - 8, BARRE), Plaque.Rail).rectTransform, Total = Pieces.Ecrire(r, "Total", "", largeur - 6 - TOTAL, 0, TOTAL, RANG, place: TextAnchor.MiddleRight), Bulle = r.gameObject.AddComponent<Infobulle>() };
                }
            }
            internal void Ecrire(int laquelle, double echelle, string total, Ton ton, Bulle bulle, params PartDeBarre[] parts)
            {
                var b = barres[laquelle]; PiecesDeProvince.Ecrire(b.Total, total, ton); b.Bulle.contenu = bulle; while (b.Parts.Count < parts.Length) b.Parts.Add(Pieces.Habiller(SocleInterface.Cadre(b.Rail, "Part", 0, 1, 0, BARRE - 2), Plaque.Plein)); float plein = b.Rail.sizeDelta.x - 2, x = 1;
                for (int k = 0; k < b.Parts.Count; k++) { var image = b.Parts[k]; float l = k < parts.Length && echelle > 0 ? Mathf.Round((float)(parts[k].Poids / echelle) * plein * 2) / 2 : 0; image.enabled = l > 0; if (l <= 0) continue; image.color = SocleInterface.Couleur(parts[k].Jeton); image.rectTransform.anchoredPosition = new Vector2(x, -1); image.rectTransform.sizeDelta = new Vector2(Mathf.Min(l, plein + 1 - x), BARRE - 2); x += l; }
            }
        }

        // Une petite case par modificateur : son icône, et un trait qui dit s'il sert ou s'il nuit ; le reste est dans son infobulle.
        internal sealed class CasesDesModificateurs
        {
            const float COTE = 34, ECART = 4, ICONE = 24;
            internal readonly RectTransform Cadre; readonly float largeur; readonly List<(RectTransform cadre, RawImage icone, Image trait, Infobulle bulle)> cases = new List<(RectTransform, RawImage, Image, Infobulle)>();
            internal CasesDesModificateurs(RectTransform parent, float largeur) { this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Modificateurs de la province", 0, 0, largeur, COTE); }
            internal float Ecrire(IReadOnlyList<(string icone, Ton ton, Bulle bulle)> lus)
            {
                while (cases.Count < lus.Count) { var c = SocleInterface.Cadre(Cadre, "Modificateur", 0, 0, COTE, COTE); Pieces.Habiller(c, Plaque.Rail, true); var icone = Signe(c, "Signe", (COTE - ICONE) / 2, 3, ICONE); var trait = SocleInterface.Cadre(c, "Effet", 3, COTE - 5, COTE - 6, 3).gameObject.AddComponent<Image>(); trait.raycastTarget = false; cases.Add((c, icone, trait, c.gameObject.AddComponent<Infobulle>())); }
                int parLigne = Mathf.Max(1, (int)((largeur + ECART) / (COTE + ECART)));
                for (int k = 0; k < cases.Count; k++) { var (c, icone, trait, bulle) = cases[k]; bool sert = k < lus.Count; if (c.gameObject.activeSelf != sert) c.gameObject.SetActive(sert); if (!sert) continue; c.anchoredPosition = new Vector2(k % parLigne * (COTE + ECART), -(k / parLigne) * (COTE + ECART)); Montrer(icone, SocleInterface.Planche(lus[k].icone)); trait.color = Pieces.Couleur(lus[k].ton); bulle.contenu = lus[k].bulle; }
                float h = Mathf.Max(1, (lus.Count + parLigne - 1) / parLigne) * (COTE + ECART) - ECART; Cadre.sizeDelta = new Vector2(largeur, h); return h;
            }
        }
    }
}
