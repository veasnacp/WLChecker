import wl_checker.main as run

if __name__ == "__main__":
    import asyncio

    try:
        asyncio.run(run.main())
    except (ValueError, TypeError) as e:
        print(f"Error: {e}")
