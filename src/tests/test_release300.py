from types import SimpleNamespace
from unittest.mock import Mock,patch
from statistics import median
import random
import updates
import strategy
import price_watch


def test_native_seller_rank_matches_reference():
    rng=random.Random(301)
    for count in (4,5,6,9,25,100):
        for _ in range(12):
            values=[(rng.randrange(count),rng.choice([1,4,9,11,11,12,15,16,19,45])) for _ in range(count*2)]
            quotes=[SimpleNamespace(price=f"{price} chaos",listing_seller=seller) for seller,price in values]
            minima={}
            for seller,price in values:
                minima[seller]=min(minima.get(seller,price),price)
            expected={}
            for i,(seller,price) in enumerate(values):
                peers=sorted(p for s,p in minima.items() if s!=seller)
                n=len(peers)
                if n<4:continue
                mid=median(peers)
                if peers[n//4]>=.7*mid and peers[(n-1)*3//4]<=1.6*mid and price<.7*mid:
                    expected[i]=(round(100*(1-price/mid)),mid,"chaos",n)
            assert price_watch.market_review(quotes)[0]==expected


@patch.object(updates,"VERSION","3.0.0")
def test_stable_notice_and_release_url():
    cfg={"network":True}
    app=SimpleNamespace(cfg=cfg,root=Mock(),version_badge=Mock(),tr=lambda a,b:a,update_color="red",version_color="gray")
    with patch.object(updates,"latest",return_value="v3.0.1"),patch.object(updates.threading,"Thread") as thread:
        thread.side_effect=lambda target,daemon:SimpleNamespace(start=target)
        updates.check(app)
        updates.check(app)
        app.root.after.call_args_list[1].args[1]()
        assert app.new_release=="v3.0.1" and thread.call_count==1
    with patch.object(updates.webbrowser,"open") as launch:
        updates.open_release(app)
        launch.assert_called_once_with("https://github.com/January-Buba/Orb-Price-Vision/releases/tag/v3.0.1")
    cfg["network"]=False
    updates.check(app)
    assert app.new_release is None


def test_buffer_is_reused():
    for _ in range(2):
        strategy.execute("range",{"values":[1,2,3]})
        buf=strategy._buffers.out
        strategy.execute("range",{"values":[1,3,7]})
        assert buf is strategy._buffers.out
