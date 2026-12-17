// Your Lambda function URL, WITHOUT a trailing slash. Get it with:
//   aws lambda get-function-url-config --function-name geyser-roster --query FunctionUrl --output text --region ap-south-1
//
// When you run the app through tests/local_server.py, this file is replaced
// on the fly so the app talks to the local fake backend instead (no AWS).
export const API_URL = "https://gv6vp4bujz5fnjzfaiethcyumm0saeaz.lambda-url.ap-south-1.on.aws/";
