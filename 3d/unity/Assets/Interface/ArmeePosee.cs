using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Interface
{
    // Une armée posée sur la carte (`CarteDeLaGuerre`) : ses figurines, que montre la vue de près ; leur dessin à la plume et sa bannière, que montre celle de loin ; le texte
    // posé de son nombre, dont l'écran montre la plaque ; et sa route. Ce qu'elle fait, ses hommes et sa place viennent du monde.
    public sealed class ArmeePosee
    {
        public const string PREFIXE = "Armée ", FIGURINE = "Figurine", DESSIN = "Dessin", BANNIERE = "Bannière", NOMBRE = "Nombre", ROUTE = "Route";
        const float TAILLE_NOMBRE = 3.5f; const int POLICE = 64; static readonly Quaternion VERS_LE_BAS = Quaternion.Euler(90, 0, 0);

        public readonly long Id; public readonly Transform Objet; public readonly TextMesh Nombre; public readonly MeshRenderer RenduDuNombre; public readonly RouteDeCarte Route;
        // La couleur que la carte donne à son pays, son écu, et le signe de ce qu'elle fait.
        public Color Pays { get; private set; } public Texture Armes { get; private set; } public string Signe { get; private set; }
        public EtatDArmee Etat { get; private set; } public int Force { get; private set; }
        // Ce que sa plaque écrit : combien ils sont.
        public string Compte { get; private set; }
        // Le premier point de sa marche, en km locaux ; nul si elle ne marche pas.
        public Vector2? Vers { get; private set; }
        // Ce qu'elle couvre à la dernière vue réglée : son milieu en local de la carte, et son rayon en km ; zéro si elle ne se voit pas.
        public Vector3 Milieu { get; private set; } public float RayonKm { get; private set; }
        readonly MeshFilter figurines, dessin, banniere; readonly MeshRenderer renduDesFigurines, renduDuDessin, renduDeLaBanniere; readonly MaterialPropertyBlock bloc = new MaterialPropertyBlock();
        // Vers où elle se tournait, en seizièmes de tour (`TroupesDeCarte.Cap`).
        int cap = TroupesDeCarte.CAPS / 4;

        public ArmeePosee(long id, Transform racine, TroupesDeCarte troupes, RouteDeCarte route, Transform objet)
        {
            Id = id; Objet = objet; Route = route; objet.SetParent(racine, false);
            (figurines, renduDesFigurines) = Piece(FIGURINE, objet, troupes.Figurines); (dessin, renduDuDessin) = Piece(DESSIN, objet, troupes.Dessins); (banniere, renduDeLaBanniere) = Piece(BANNIERE, dessin.transform, troupes.Bannieres);
            var police = SocleInterface.Police(titre: true); Nombre = new GameObject(NOMBRE).AddComponent<TextMesh>(); Nombre.transform.SetParent(objet, false); Nombre.transform.localRotation = VERS_LE_BAS;
            Nombre.font = police; RenduDuNombre = Nombre.GetComponent<MeshRenderer>(); RenduDuNombre.sharedMaterial = police.material; Nombre.fontSize = POLICE; Nombre.characterSize = TAILLE_NOMBRE; Nombre.anchor = TextAnchor.MiddleCenter; Nombre.color = SocleInterface.Couleur("encre");
        }
        static (MeshFilter, MeshRenderer) Piece(string nom, Transform parent, Material matiere)
        {
            var piece = new GameObject(nom, typeof(MeshFilter), typeof(MeshRenderer)); piece.transform.SetParent(parent, false); var rendu = piece.GetComponent<MeshRenderer>(); rendu.sharedMaterial = matiere; rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.receiveShadows = false; return (piece.GetComponent<MeshFilter>(), rendu);
        }

        // Ce que le monde dit d'elle, et les armes de son pays ; inconnues, sa bannière et son écu sont unis.
        public void Lire(ArmeeLue lue, Color pays, ArmesLues armes, string idDuPays, Vector2? vers)
        {
            Pays = pays; Armes = Blasons.De(armes, idDuPays, pays); Signe = CarteDeLaGuerre.Signe(lue); Etat = CarteDeLaGuerre.Etat(lue); Force = TroupesDeCarte.Force(lue.Hommes); Vers = vers; Nombre.text = Compte = CarteDeLaGuerre.Compte(lue);
            Texture2D etoffe = Blasons.Banniere(armes, idDuPays, pays); bloc.Clear(); bloc.SetColor(TroupesDeCarte.LIVREE, Blasons.Livree(armes, idDuPays, pays)); renduDuDessin.SetPropertyBlock(bloc);
            bloc.SetTexture(TroupesDeCarte.ECU, Armes); bloc.SetTexture(TroupesDeCarte.BANNIERE, etoffe); renduDesFigurines.SetPropertyBlock(bloc); bloc.Clear(); bloc.SetTexture(VignettesDeCarte.IMAGE, etoffe); renduDeLaBanniere.SetPropertyBlock(bloc);
        }

        // De quoi elle a l'air dans cette vue. `metre` : les km que prend un mètre de ses hommes ; `cote` : ceux du côté de son dessin.
        public TroupesDeCarte.Groupe Groupe(TroupesDeCarte troupes) => troupes.Dresser(Etat, Force, cap);
        public TroupesDeCarte.Dessin ALaPlume(TroupesDeCarte troupes) => troupes.ALaPlume(Etat, Force, Vers == null || Vers.Value.x >= Objet.localPosition.x);
        // Se tient là, tournée vers ce point : vers où elle marche, ou ce qu'elle assiège.
        public TroupesDeCarte.Groupe Tourner(TroupesDeCarte troupes, Vector2 camp, Vector2 vers) { if (Etat != EtatDArmee.Camp && (vers - camp).sqrMagnitude > 1e-6f) cap = TroupesDeCarte.Cap(vers - camp); return Groupe(troupes); }
        public void Dresser(TroupesDeCarte.Groupe groupe, Vector3 camp, float metre, bool montre)
        {
            if (figurines.gameObject.activeSelf != montre) figurines.gameObject.SetActive(montre); if (!montre) return;
            if (figurines.sharedMesh != groupe.Maillage) figurines.sharedMesh = groupe.Maillage; figurines.transform.localPosition = camp - Objet.localPosition; figurines.transform.localScale = Vector3.one * metre;
        }
        public void Dessiner(TroupesDeCarte.Dessin image, Vector3 pied, float cote, bool montre)
        {
            if (dessin.gameObject.activeSelf != montre) dessin.gameObject.SetActive(montre); if (!montre) return;
            if (dessin.sharedMesh != image.Image) { dessin.sharedMesh = image.Image; banniere.sharedMesh = image.Banniere; } dessin.transform.localPosition = pied - Objet.localPosition; dessin.transform.localScale = Vector3.one * cote;
        }
        // L'ombre de ses figurines, quand elles se montrent.
        public void Porter(TroupesDeCarte troupes, CommandBuffer ordres) { if (figurines.gameObject.activeInHierarchy) troupes.Porter(ordres, figurines.sharedMesh, figurines.transform.localToWorldMatrix); }
        // Ce qu'elle couvre, et où son nombre se lit, en local de la carte.
        public void Couvrir(Vector3 milieu, float rayonKm, Vector3 nombre) { Milieu = milieu; RayonKm = rayonKm; Nombre.transform.localPosition = nombre - Objet.localPosition; }
    }
}
