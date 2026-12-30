# practice using dictionaries
# Dict is used like this: key: value and commas to seperate pairs


county_codes = {
    "001": "Adams",
    "013": "Boulder",
    "031": "Denver",
    "069": "Larimer",
    "077": "Mesa"
}

print(county_codes["031"])

county_codes["041"] = "El Paso"
print(county_codes)
print(len(county_codes))

for code, name in county_codes.items():
    print(f"{code} is {name} County")