from fastapi import FastAPI, Request, Response

app = FastAPI()


@app.get("/create")
def create_cookie(response: Response):

    response.set_cookie(
        key="username",
        value="Min",
        max_age=3600
        
    )

    return {"message": "Cookie created"}

@app.get("/read")
def read_cookie(request: Request):

    username = request.cookies.get("username")

    return {"username": username}