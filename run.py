from app import create_app

app = create_app()

if __name__ == '__main__':
    # debug=True restarts the server automatically whenever code changes are saved
    app.run(debug=True)
