const analyticsDatabase = process.env.MONGO_DATABASE || "uniselecciones_analytics";
const apiUsername = process.env.MONGO_API_USERNAME;
const apiPassword = process.env.MONGO_API_PASSWORD;

if (!apiUsername || !apiPassword) {
  throw new Error("MONGO_API_USERNAME and MONGO_API_PASSWORD are required.");
}

db.getSiblingDB(analyticsDatabase).createUser({
  user: apiUsername,
  pwd: apiPassword,
  roles: [{ role: "readWrite", db: analyticsDatabase }],
});
