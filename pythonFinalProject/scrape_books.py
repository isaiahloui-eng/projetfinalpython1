import requests
from bs4 import BeautifulSoup
import pandas as pd
from urllib.parse import urljoin
import time
import os
import re

URL_BASE = "http://books.toscrape.com/"
DOSSIER_SORTIE = "outputs"
DOSSIER_CSV = os.path.join(DOSSIER_SORTIE, "csv")
DOSSIER_IMAGES = os.path.join(DOSSIER_SORTIE, "images")


def nettoyer_nom_fichier(texte):
    
    texte = texte.lower()
    texte = re.sub(r'[^\w\s-]', '', texte)
    texte = re.sub(r'[-\s]+', '-', texte)
    return texte[:50]  
s

def extraire_livre(article):
    try:
        titre = article.select_one("h3 a")["title"].strip()
        lien_relatif = article.select_one("h3 a")["href"]
        lien_produit = urljoin(URL_BASE, lien_relatif)

        prix_texte = article.select_one(".price_color").text.strip()
        try:
            prix = float(prix_texte.replace("£", "").strip())
        except:
            prix = None

        disponibilite = article.select_one(".availability").text.strip()
        
        classes_note = article.select_one("p.star-rating")["class"]
        note = [c for c in classes_note if c != "star-rating"][0]

        return {
            "titre": titre,
            "prix": prix,
            "disponibilite": disponibilite,
            "note": note,
            "lien_produit": lien_produit
        }

    except Exception as e:
        print("Erreur extraction:", e)
        return None


def extraire_details_produit(url):
    try:
        reponse = requests.get(url, timeout=10)
        reponse.raise_for_status()
        soupe = BeautifulSoup(reponse.text, "html.parser")
        
        # UPC
        table = soupe.select_one("table.table-striped")
        upc = None
        if table:
            lignes = table.find_all("tr")
            for ligne in lignes:
                th = ligne.find("th")
                if th and "UPC" in th.text:
                    upc = ligne.find("td").text.strip()
                    break
        
        breadcrumb = soupe.select("ul.breadcrumb li")
        categorie = "Non-definie"
        if len(breadcrumb) >= 3:
            categorie = breadcrumb[2].text.strip()
        
        image = soupe.select_one("div.item.active img")
        url_image = None
        if image and image.get("src"):
            url_image = urljoin(URL_BASE, image["src"])
        
        return {
            "upc": upc,
            "categorie": categorie,
            "url_image": url_image
        }
    except Exception as e:
        print("Erreur details:", e)
        return {"upc": None, "categorie": "Erreur", "url_image": None}


def telecharger_image(url_image, chemin_destination):
    try:
        reponse = requests.get(url_image, timeout=10)
        reponse.raise_for_status()
        
        with open(chemin_destination, 'wb') as f:
            f.write(reponse.content)
        return True
    except Exception as e:
        print("Erreur", e)
        return False


def recuperer_categories():
    
    print("Recuperation ")
    try:
        reponse = requests.get(URL_BASE, timeout=10)
        reponse.raise_for_status()
        soupe = BeautifulSoup(reponse.text, "html.parser")
        
        categories = []
        nav_list = soupe.select("div.side_categories ul li ul li a")
        
        for lien in nav_list:
            nom = lien.text.strip()
            url = urljoin(URL_BASE, lien['href'])
            categories.append({"nom": nom, "url": url})
        
        print(f"  {len(categories)} categories trouvees")
        return categories
    
    except Exception as e:
        print("Erreur categories:", e)
        return []


def scraper_categorie(nom_categorie, url_categorie):
    print(f"\n--- Scraping categorie: {nom_categorie} ---")
    livres = []
    page_num = 1
    url_courante = url_categorie
    
    while url_courante:
        print(f"  Page {page_num}: {url_courante}")
        
        try:
            reponse = requests.get(url_courante, timeout=10)
            reponse.raise_for_status()
        except Exception as e:
            print("Erreur:", e)
            break
        
        soupe = BeautifulSoup(reponse.text, "html.parser")
        articles = soupe.select("article.product_pod")
        
        print(f"    {len(articles)} livres sur cette page")
        
        for article in articles:
            livre = extraire_livre(article)
            if livre and livre["lien_produit"]:
                
                details = extraire_details_produit(livre["lien_produit"])
                livre.update(details)
                livres.append(livre)
                time.sleep(0.3)  
        
        bouton_next = soupe.select_one("li.next a")
        if bouton_next:
            url_relative = bouton_next['href']
            base_url = url_courante.rsplit('/', 1)[0]
            url_courante = urljoin(base_url + '/', url_relative)
            page_num += 1
            time.sleep(1)
        else:
            url_courante = None
    
    print(f"  Total: {len(livres)} livres: {nom_categorie}")
    return livres


def sauvegarder_categorie(nom_categorie, livres):
    if not livres:
        print("  Aucun livre ")
        return
    
    
    nom_fichier = nettoyer_nom_fichier(nom_categorie)
    chemin_csv = os.path.join(DOSSIER_CSV, f"category_{nom_fichier}.csv")
    
    df = pd.DataFrame(livres)
    df.to_csv(chemin_csv, index=False, encoding='utf-8')
    print(f"  CSV sauvegarde: {chemin_csv}")
    
    dossier_images_cat = os.path.join(DOSSIER_IMAGES, nom_fichier)
    os.makedirs(dossier_images_cat, exist_ok=True)
    
    nb_images = 0
    for livre in livres:
        if livre.get("url_image") and livre.get("upc"):
            titre_slug = nettoyer_nom_fichier(livre["titre"])
            nom_image = f"{livre['upc']}_{titre_slug}.jpg"
            chemin_image = os.path.join(dossier_images_cat, nom_image)
            
            if telecharger_image(livre["url_image"], chemin_image):
                nb_images += 1
    
    print(f"  {nb_images} images: {dossier_images_cat}")


def main():
    print("Début \n")
    
    os.makedirs(DOSSIER_CSV, exist_ok=True)
    os.makedirs(DOSSIER_IMAGES, exist_ok=True)
    
    categories = recuperer_categories()
    
    if not categories:
        print(" erreur ")
        return
    
    for cat in categories:
        livres = scraper_categorie(cat["nom"], cat["url"])
        sauvegarder_categorie(cat["nom"], livres)
        time.sleep(1)
    
    print("\n fin ")
    print(f" CSV {DOSSIER_CSV}")
    print(f"Images {DOSSIER_IMAGES}")


if __name__ == "__main__":
    main()