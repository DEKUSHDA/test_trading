        "--execute-demo",
        action="store_true",
        help="Binance Spot Demo Orders erlauben"
    )

    args = parser.parse_args()

    load_dotenv(ROOT / ".env")

    state = State(
        ROOT / "bot_data" / "state.sqlite3"
    )

    if args.command == "pending":
        print("Ungeklärte Orders:", state.pending())
        return

    api = BinanceDemo()

    if args.command == "inspect-orders":
        # Read-only: nichts automatisch als FILLED markieren.
        unresolved = state.unresolved_orders()
        if not unresolved:
            print("Keine ungeklärten Orders in SQLite.")
        for client_id, symbol, side, local_status in unresolved:
            try:
                remote = api.order_by_client_id(symbol, client_id)
                print(f"{symbol} {side}: lokal={local_status}, "
                      f"Binance={remote.get('status')}, "
                      f"executedQty={remote.get('executedQty')}, "
                      f"client_id={client_id}")
            except Exception as exc:
                print(f"{symbol} {client_id}: Abfrage fehlgeschlagen: {exc}")
        print("Nur Diagnose: Positionen und Orders vor manueller Freigabe abgleichen.")
        return

    if args.command == "balance":
        msg = (
            "📊 Binance Spot Demo Kontostand\n"
            + summary(api)
        )

        print(msg)

        try:
            send_alert(msg)
        except Exception as exc:
            print(f"Telegram-Fehler: {exc}")

        return

    print("\n===================================")
    print("BINANCE SPOT DEMO TRADING BOT")
    print("===================================")

    print(
        "Strategie:",
        "GEMINI KI" if args.ai else "5-TAGE-STRATEGIE"
    )

    print(
        "Modus:",
        "DEMO-ORDERS AKTIV"
        if args.execute_demo
        else "DRY-RUN"
    )

    print(f"Intervall: {INTERVAL_SECONDS} Sekunden")

    selected_cycle = cycle_ai if args.ai else cycle

    if args.command == "once":
        selected_cycle(
            api,
            state,
            args.execute_demo
        )

    else:
        print("Bot gestartet. Abbruch mit Strg+C.")

        try:
            while True:
                selected_cycle(
                    api,
                    state,
                    args.execute_demo
                )

                time.sleep(INTERVAL_SECONDS)

        except KeyboardInterrupt:
            print("\nBot beendet.")


if __name__ == "__main__":
    main()
