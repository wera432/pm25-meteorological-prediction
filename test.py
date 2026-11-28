from zipfile import ZipFile

file_path = "data/raw/era5/AT0ILL1/era5_2020_01.nc"

with ZipFile(file_path) as z:
    print("Files inside archive:")
    for name in z.namelist():
        info = z.getinfo(name)
        print(name, info.file_size)