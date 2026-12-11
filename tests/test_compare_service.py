from app.compare_service import infer_tone


def test_complaint_text_gets_an_apology_tone():
    assert infer_tone("抱歉，这批货的发网确实偏紧") == "apologetic"
    assert infer_tone("Sorry, the wrong item was shipped") == "apologetic"
    assert infer_tone("Perdón por el retraso del envío") == "apologetic"


def test_quote_text_gets_the_direct_tone():
    assert infer_tone("这款单价多少？有现货吗") == "direct"
    assert infer_tone("What is your MOQ and lead time?") == "direct"
    assert infer_tone("¿Cuál es el precio y el stock?") == "direct"


def test_plain_update_falls_back_to_neutral_business():
    assert infer_tone("我们下周安排生产，好了通知你") == "neutral-business"
    assert infer_tone("Thanks, I will check with my客户 tomorrow") == "neutral-business"


def test_apology_wins_over_price_when_both_appear():
    # 「抱歉 + 退款 + 多少钱」这种混在一起的，先按致歉处理，别把投诉聊成报价。
    assert infer_tone("抱歉，退款金额是多少？") == "apologetic"
