import numpy as np
import pandas as pd
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

# 1. Membuat Dummy Data Makanan (Kalori, Protein, Lemak, Karbohidrat)
np.random.seed(42)
n_samples = 150

data = {
    'nama_makanan': [f'Menu_{i}' for i in range(1, n_samples + 1)],
    'kalori': np.random.randint(150, 850, n_samples),
    'protein': np.random.randint(5, 55, n_samples),
    'lemak': np.random.randint(3, 45, n_samples),
    'karbohidrat': np.random.randint(10, 110, n_samples)
}

df = pd.DataFrame(data)

# 2. Normalisasi Fitur Makronutrisi
features = ['kalori', 'protein', 'lemak', 'karbohidrat']
scaler = StandardScaler()
X_scaled = scaler.fit_transform(df[features])

# 3. Pelatihan Model GMM (Contoh: 3 Cluster berdasarkan profil diet)
# Kategori cluster: 0 = High Protein/Fitness, 1 = Low Calorie/Cutting, 2 = High Energy/Bulking
gmm = GaussianMixture(n_components=3, covariance_type='full', random_state=42)
gmm.fit(X_scaled)

# 4. Prediksi dan Probabilitas Keanggotaan Cluster
df['cluster'] = gmm.predict(X_scaled)
df['confidence'] = np.max(gmm.predict_proba(X_scaled), axis=1)

# Menampilkan sampel hasil pengelompokan terbaik
print(df.sort_values(by='confidence', ascending=False).head(10))